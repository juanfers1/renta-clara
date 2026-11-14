"""SQLite authority; money is stored as integer-cent strings, never float."""
import hashlib
import html
import io
import json
import re
import secrets
import shutil
import sqlite3
import time
import threading
import zipfile
from pathlib import Path
from extraction import (
    ANNUAL_PRIVATE_KINDS, EMPLOYMENT_KINDS, EMPLOYMENT_LABELS, EMPLOYMENT_TAX_LABELS,
    FILING_RECEIPT, ISSUER_FIELD, ISSUER_LABEL, LABELS, normalize,
)
import annual
import renta_2025

SCHEMA = """
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE NOT NULL,salt TEXT NOT NULL,password TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,user_id TEXT NOT NULL,csrf TEXT NOT NULL,expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS resets(token TEXT PRIMARY KEY,user_id TEXT NOT NULL,expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY,owner TEXT NOT NULL,identity TEXT NOT NULL,year TEXT NOT NULL,label TEXT NOT NULL,created INTEGER NOT NULL,workflow TEXT NOT NULL DEFAULT 'draft' CHECK(workflow IN ('draft','exogena')));
CREATE TABLE IF NOT EXISTS annual_profiles(case_id TEXT PRIMARY KEY, employments TEXT NOT NULL CHECK(employments IN ('one','two','other')));
CREATE TABLE IF NOT EXISTS annual_tax_answers(case_id TEXT PRIMARY KEY, answers TEXT NOT NULL, revision INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY,case_id TEXT NOT NULL,kind TEXT NOT NULL,version INTEGER NOT NULL,name TEXT NOT NULL,sha TEXT NOT NULL,extracted TEXT NOT NULL,deleted INTEGER DEFAULT 0,created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS exogena_reports(id TEXT PRIMARY KEY,case_id TEXT NOT NULL,version INTEGER NOT NULL,name TEXT NOT NULL,sha TEXT NOT NULL,original BLOB NOT NULL,extracted TEXT NOT NULL,created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS exogena_confirmations(id INTEGER PRIMARY KEY AUTOINCREMENT,report_id TEXT NOT NULL,row_number INTEGER NOT NULL,account TEXT NOT NULL,author TEXT NOT NULL,created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS exogena_epochs(case_id TEXT PRIMARY KEY,token TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS revisions(id INTEGER PRIMARY KEY AUTOINCREMENT,doc_id TEXT NOT NULL,values_json TEXT NOT NULL,author TEXT NOT NULL,created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS notes(id TEXT PRIMARY KEY,case_id TEXT NOT NULL,kind TEXT NOT NULL,text TEXT NOT NULL,revision TEXT NOT NULL,author TEXT NOT NULL,created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS review_responses(note_id TEXT PRIMARY KEY,event_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT,case_id TEXT,actor TEXT NOT NULL,event TEXT NOT NULL,resource TEXT NOT NULL,created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS operations(owner TEXT NOT NULL,id TEXT NOT NULL,path TEXT NOT NULL,fingerprint TEXT NOT NULL,status INTEGER NOT NULL,response TEXT NOT NULL,PRIMARY KEY(owner,id));
CREATE TABLE IF NOT EXISTS case_access(id TEXT PRIMARY KEY,case_id TEXT NOT NULL,reviewer TEXT NOT NULL,created INTEGER NOT NULL,revoked INTEGER);
CREATE UNIQUE INDEX IF NOT EXISTS active_case_reviewer ON case_access(case_id,reviewer) WHERE revoked IS NULL;
CREATE TABLE IF NOT EXISTS review_events(seq INTEGER PRIMARY KEY AUTOINCREMENT,id TEXT UNIQUE NOT NULL,case_id TEXT NOT NULL,grant_id TEXT NOT NULL,author TEXT NOT NULL,kind TEXT NOT NULL,text TEXT NOT NULL,revision TEXT NOT NULL,review_revision TEXT NOT NULL,sources_json TEXT NOT NULL,created INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS review_followup_closures(event_id TEXT PRIMARY KEY,request_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS pending_file_deletions(doc_id TEXT PRIMARY KEY);
"""


def uid():
    return secrets.token_hex(16)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def money(cents):
    if cents is None:
        return "Sin dato"
    value = int(cents)
    whole, fraction = divmod(abs(value), 100)
    return ("−" if value < 0 else "") + "$ " + f"{whole:,}".replace(",", ".") + (f",{fraction:02}" if fraction else "") + " COP"


class ClosingConnection(sqlite3.Connection):
    """Commit or roll back normally, then release the SQLite handle."""
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


class Store:
    def __init__(self, root):
        self.file_lock = threading.RLock()
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.root.chmod(0o700)
        stat = self.root.stat()
        self.root_identity = (stat.st_dev, stat.st_ino)
        with self.connect() as db:
            db.executescript(SCHEMA)
            db.execute("BEGIN IMMEDIATE")
            if "workflow" not in {column["name"] for column in db.execute("PRAGMA table_info(cases)")}:
                db.execute("ALTER TABLE cases ADD COLUMN workflow TEXT NOT NULL DEFAULT 'draft' CHECK(workflow IN ('draft','exogena'))")
        (self.root / "data.sqlite").chmod(0o600)

    def connect(self):
        stat = self.root.stat()
        if (stat.st_dev, stat.st_ino) != self.root_identity:
            raise OSError("El almacén cambió de ubicación mientras el servidor estaba activo.")
        db = sqlite3.connect(self.root / "data.sqlite", timeout=15, factory=ClosingConnection)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA secure_delete=ON")
        db.execute("PRAGMA temp_store=MEMORY")
        return db

    def audit(self, db, actor, event, resource, case_id=None):
        db.execute("INSERT INTO audit(case_id,actor,event,resource,created) VALUES(?,?,?,?,?)",
                   (case_id, actor, event, resource, int(time.time())))

    def own_case(self, db, user, case_id):
        case = db.execute("SELECT * FROM cases WHERE id=? AND owner=?", (case_id, user)).fetchone()
        if not case:
            raise LookupError("Recurso no disponible.")
        return dict(case)

    def erase_case(self, db, user, case_id):
        self.own_case(db, user, case_id)
        db.execute("INSERT OR IGNORE INTO pending_file_deletions SELECT id FROM docs WHERE case_id=?", (case_id,))
        db.execute("DELETE FROM revisions WHERE doc_id IN (SELECT id FROM docs WHERE case_id=?)", (case_id,))
        db.execute("DELETE FROM exogena_confirmations WHERE report_id IN (SELECT id FROM exogena_reports WHERE case_id=?)", (case_id,))
        db.execute("DELETE FROM review_responses WHERE note_id IN (SELECT id FROM notes WHERE case_id=?)", (case_id,))
        db.execute("DELETE FROM review_followup_closures WHERE event_id IN (SELECT id FROM review_events WHERE case_id=?)", (case_id,))
        db.execute("DELETE FROM operations WHERE path=? OR path GLOB ? OR (path='/api/cases' AND json_extract(response, '$.id')=?)",
                   (f"/api/cases/{case_id}", f"/api/cases/{case_id}/*", case_id))
        for doc in db.execute("SELECT id FROM docs WHERE case_id=?", (case_id,)):
            db.execute("DELETE FROM operations WHERE path GLOB ?", (f"/api/documents/{doc['id']}/*",))
        for table in ("docs", "exogena_reports", "exogena_epochs", "notes", "review_events", "case_access", "audit", "annual_profiles", "annual_tax_answers"):
            db.execute(f"DELETE FROM {table} WHERE case_id=?", (case_id,))
        db.execute("DELETE FROM cases WHERE id=?", (case_id,))

    def finish_file_deletions(self):
        with self.file_lock, self.connect() as db:
            for row in db.execute("SELECT doc_id FROM pending_file_deletions").fetchall():
                doc_id = row["doc_id"]
                if not re.fullmatch(r"[a-f0-9]{32}", doc_id):
                    continue
                try:
                    shutil.rmtree(self.root / "files" / doc_id)
                except FileNotFoundError:
                    pass
                except OSError:
                    continue
                db.execute("DELETE FROM pending_file_deletions WHERE doc_id=?", (doc_id,))
            return db.execute("SELECT 1 FROM pending_file_deletions LIMIT 1").fetchone() is not None

    def queue_orphan_files(self, db):
        directory = self.root / "files"
        if not directory.is_dir():
            return
        active = {row["id"] for row in db.execute("SELECT id FROM docs WHERE deleted=0")}
        for path in directory.iterdir():
            if path.is_dir() and re.fullmatch(r"[a-f0-9]{32}", path.name) and path.name not in active:
                db.execute("INSERT OR IGNORE INTO pending_file_deletions VALUES(?)", (path.name,))

    def own_doc(self, db, user, doc_id):
        doc = db.execute("SELECT d.* FROM docs d JOIN cases c ON c.id=d.case_id WHERE d.id=? AND c.owner=? AND d.deleted=0", (doc_id, user)).fetchone()
        if not doc:
            raise LookupError("Recurso no disponible.")
        return dict(doc)

    def read_case(self, db, user, case_id):
        case = db.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
        if not case:
            raise LookupError("Recurso no disponible.")
        if case["owner"] == user:
            return dict(case), "owner", None
        grant = db.execute("SELECT id FROM case_access WHERE case_id=? AND reviewer=? AND revoked IS NULL", (case_id, user)).fetchone()
        if not grant:
            raise LookupError("Recurso no disponible.")
        return dict(case), "reviewer", grant["id"]

    def read_doc(self, db, user, doc_id):
        doc = db.execute("SELECT * FROM docs WHERE id=? AND deleted=0", (doc_id,)).fetchone()
        if not doc:
            raise LookupError("Recurso no disponible.")
        _, role, _ = self.read_case(db, user, doc["case_id"])
        if role == "reviewer":
            if doc["kind"] in ANNUAL_PRIVATE_KINDS:
                raise LookupError("Recurso no disponible.")
            latest = db.execute("SELECT id FROM docs WHERE case_id=? AND kind=? AND deleted=0 ORDER BY version DESC LIMIT 1", (doc["case_id"], doc["kind"])).fetchone()
            if not latest or latest["id"] != doc_id:
                raise LookupError("Recurso no disponible.")
        return dict(doc)

    def list_cases(self, db, user):
        rows = db.execute("SELECT c.*, CASE WHEN c.owner=? THEN 'owner' ELSE 'reviewer' END AS role FROM cases c WHERE c.owner=? OR EXISTS(SELECT 1 FROM case_access a WHERE a.case_id=c.id AND a.reviewer=? AND a.revoked IS NULL) ORDER BY c.created DESC,c.id", (user, user, user))
        return [dict(row) for row in rows]

    def set_annual_profile(self, db, owner, case_id, employments):
        case = self.own_case(db, owner, case_id)
        if not annual.supported(case) or employments not in ("one", "two", "other"):
            raise ValueError("Selecciona una opción sobre tus empleadores de 2025.")
        db.execute("INSERT INTO annual_profiles VALUES(?,?) ON CONFLICT(case_id) DO UPDATE SET employments=excluded.employments", (case_id, employments))
        return {"ok": True}

    def set_annual_answers(self, db, owner, case_id, data):
        case = self.own_case(db, owner, case_id)
        if not annual.supported(case):
            raise LookupError()
        group = renta_2025.validate_answers(data.get("group"), data.get("answers"))
        saved = db.execute("SELECT answers,revision FROM annual_tax_answers WHERE case_id=?", (case_id,)).fetchone()
        revision = saved["revision"] if saved else 0
        if type(data.get("revision")) is not int or data["revision"] != revision:
            raise ValueError("El caso cambió en otra ventana. Actualiza antes de guardar estos datos.")
        answers = json.loads(saved["answers"]) if saved else {}
        updated = {**answers, **group}
        if updated != answers:
            db.execute("INSERT INTO annual_tax_answers VALUES(?,?,?) ON CONFLICT(case_id) DO UPDATE SET answers=excluded.answers,revision=excluded.revision",
                       (case_id, json.dumps(updated), revision + 1))
        return {"ok": True}

    def annual_package(self, snap):
        guided = snap["annual"]
        documents = [doc for doc in guided["certificates"] if doc["confirmed"]]
        if not documents and guided["intake"]["state"] != "disponible":
            raise ValueError("Carga el Excel o confirma un certificado para descargar el resumen.")
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as bundle:
            bundle.writestr("resumen.html", annual.report(snap, money, packaged=True))
            for index, doc in enumerate(documents, 1):
                bundle.write(self.root / "files" / doc["id"] / "original.pdf", f"soportes/empleo-{index}.pdf")
        return output.getvalue()

    def grant_access(self, db, owner, case_id, email):
        self.own_case(db, owner, case_id)
        reviewer = db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if not reviewer or reviewer["id"] == owner:
            raise ValueError("No se pudo dar acceso. Usa el correo exacto de otra cuenta local ya creada.")
        current = db.execute("SELECT id FROM case_access WHERE case_id=? AND reviewer=? AND revoked IS NULL", (case_id, reviewer["id"])).fetchone()
        if current:
            return {"id": current["id"], "already_shared": True}
        grant_id = uid()
        db.execute("INSERT INTO case_access VALUES(?,?,?,?,NULL)", (grant_id, case_id, reviewer["id"], int(time.time())))
        self.audit(db, owner, "acceso_revisor_otorgado", grant_id, case_id)
        return {"id": grant_id, "already_shared": False}

    def revoke_access(self, db, owner, case_id, grant_id):
        self.own_case(db, owner, case_id)
        grant = db.execute("SELECT * FROM case_access WHERE id=? AND case_id=?", (grant_id, case_id)).fetchone()
        if not grant:
            raise LookupError("Recurso no disponible.")
        if grant["revoked"] is None:
            db.execute("UPDATE case_access SET revoked=? WHERE id=?", (int(time.time()), grant_id))
            self.audit(db, owner, "acceso_revisor_revocado", grant_id, case_id)
        return {"ok": True}

    def add_review(self, db, user, case_id, data):
        snap = self.snapshot(db, user, case_id)
        if snap["role"] != "reviewer":
            raise ValueError("El titular prepara el contexto; la revisión la registra otra cuenta con acceso explícito.")
        kind, text = data.get("kind"), str(data.get("text", "")).strip()
        if kind not in ("comment", "request", "conclusion", "followup") or not 5 <= len(text) <= 4000:
            raise ValueError("Escribe de 5 a 4.000 caracteres y elige un tipo de revisión.")
        if data.get("review_revision") != snap["review_revision"] or data.get("grant_id") != snap["grant_id"]:
            raise ValueError("La evidencia, el contexto o el acceso cambiaron. Actualiza antes de guardar la revisión.")
        if kind == "conclusion" and (not snap["active_comparable"] or data.get("ack_scope") is not True):
            raise ValueError("Para registrar una revisión acotada necesitas fuentes comparables y confirmar su alcance limitado.")
        if kind == "followup" and data.get("request_id") not in [event["id"] for event in snap["my_answered_clarifications"]]:
            raise ValueError("No hay una respuesta vigente a tu solicitud. Actualiza antes de cerrar el seguimiento.")
        sources = [{"id": d["id"], "kind": d["kind"], "version": d["version"], "sha": d["sha"], "revision_id": d["revision_id"], "fields": d["confirmed"]} for d in snap["documents"]]
        if snap["exogena_reports"]:
            report = snap["exogena_reports"][0]
            comparison = snap["exogena_comparison"]
            sources.append({"id": report["id"], "kind": "exogena", "version": report["version"], "sha": report["sha"], "revision_id": report["confirmation"]["id"] if report["confirmation"] else 0, "fields": None, "cell": comparison.get("cell"), "balance": comparison.get("exogena")})
        event_id = uid()
        db.execute("INSERT INTO review_events(id,case_id,grant_id,author,kind,text,revision,review_revision,sources_json,created) VALUES(?,?,?,?,?,?,?,?,?,?)", (event_id, case_id, snap["grant_id"], user, kind, text, snap["revision"], snap["review_revision"], json.dumps(sources), int(time.time())))
        if kind == "followup":
            db.execute("INSERT INTO review_followup_closures(event_id,request_id) VALUES(?,?)", (event_id, data["request_id"]))
        self.audit(db, user, "revision_registrada_" + kind, event_id, case_id)
        return {"id": event_id}

    def public_doc(self, db, row):
        doc = dict(row)
        doc["extracted"] = json.loads(doc["extracted"])
        revisions = db.execute("SELECT id,values_json,created FROM revisions WHERE doc_id=? ORDER BY id DESC", (doc["id"],)).fetchall()
        doc["confirmed"] = json.loads(revisions[0]["values_json"]) if revisions else None
        doc["revision_id"] = revisions[0]["id"] if revisions else 0
        doc["history"] = [{"id": r["id"], "created": r["created"], "fields": json.loads(r["values_json"])} for r in revisions]
        return doc

    def exogena_state(self, db, case_id):
        rows = db.execute("SELECT id,case_id,version,name,sha,extracted,created FROM exogena_reports WHERE case_id=? ORDER BY version DESC", (case_id,)).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["extracted"] = json.loads(item["extracted"])
            confirmation = db.execute("SELECT id,row_number,account,created FROM exogena_confirmations WHERE report_id=? ORDER BY id DESC LIMIT 1", (item["id"],)).fetchone()
            item["confirmation"] = dict(confirmation) if confirmation else None
            result.append(item)
        return result

    def confirm_exogena(self, db, user, case_id, data):
        import re
        from decimal import Decimal
        case = self.own_case(db, user, case_id)
        reports = self.exogena_state(db, case_id)
        if not reports or reports[0]["id"] != data.get("report_id"):
            raise ValueError("El reporte cambió. Actualiza antes de confirmar.")
        report = reports[0]
        current = report["confirmation"]["id"] if report["confirmation"] else 0
        if type(data.get("expected_confirmation")) is not int or data["expected_confirmation"] != current:
            raise ValueError("La confirmación cambió. Actualiza antes de guardar.")
        if data.get("ack") is not True:
            raise ValueError("Confirma que revisaste la fila, cuenta y alcance del saldo.")
        extracted = report["extracted"]
        if not extracted.get("titular_coincide") or extracted["anio"] != case["year"]:
            raise ValueError("El titular o año del reporte no coincide con el caso.")
        row_number = data.get("row_number")
        matches = [r for r in extracted["registros"] if r["fuente"]["fila"] == row_number]
        if type(row_number) is not int or len(matches) != 1:
            raise ValueError("Selecciona una fila existente.")
        row = matches[0]
        if row["detalle"].strip().lower() != "saldo cuentas bancarias (titular principal)":
            raise ValueError("Este cotejo admite únicamente una fila de saldo de cuenta bancaria.")
        if not row.get("reportante_nit"):
            raise ValueError("Falta el NIT del informante. Vuelve a cargar el Excel original con ese dato.")
        accounts = re.findall(r"Número de Cuenta / Documento:\s*([0-9]{5,20})\s*(?=\||$)", row["informacion_adicional"], re.I)
        if len(accounts) != 1:
            raise ValueError("La fila debe identificar una única cuenta completa y legible.")
        amount = Decimal(row["valor"]) * 100
        if amount != amount.to_integral_value() or amount > Decimal("999999999999999999999"):
            raise ValueError("El saldo no se puede representar en centavos.")
        account = accounts[0]
        if report["confirmation"] and report["confirmation"]["row_number"] == row_number:
            return {"ok": True}
        db.execute("INSERT INTO exogena_confirmations(report_id,row_number,account,author,created) VALUES(?,?,?,?,?)", (report["id"], row_number, account, user, int(time.time())))
        self.audit(db, user, "fila_exogena_confirmada", report["id"], case_id)
        return {"ok": True}

    def compare_exogena(self, case, report, docs):
        from decimal import Decimal
        if not report:
            return {"comparable": False, "reason": "Carga el Excel de información exógena del año del caso."}
        if not report["confirmation"]:
            if not any(r["detalle"].strip().lower() == "saldo cuentas bancarias (titular principal)" for r in report["extracted"]["registros"]):
                return {"comparable": False, "reason": "El reporte no incluye filas de saldo de cuenta bancaria para este cotejo."}
            return {"comparable": False, "reason": "Confirma la fila del saldo en el reporte actual."}
        if not docs.get("bank") or not docs["bank"]["confirmed"]:
            return {"comparable": False, "reason": "Confirma los campos del soporte bancario actual."}
        row = next((r for r in report["extracted"]["registros"] if r["fuente"]["fila"] == report["confirmation"]["row_number"]), None)
        bank = docs["bank"]["confirmed"]
        if not row or any((bank["identity"]["value"] != case["identity"], bank["year"]["value"] != case["year"], bank["date"]["value"] != case["year"] + "-12-31", bank["account"]["value"] != report["confirmation"]["account"], bank["currency"]["value"] != "COP", bank["ownership"]["value"] != "100%", bank["concept"]["value"] != "saldo_cuenta")):
            return {"comparable": False, "reason": "El soporte bancario no cumple las condiciones de titular, cuenta, año, fecha, moneda o alcance individual."}
        bank_issuer = bank.get(ISSUER_FIELD, {}).get("value")
        if not row.get("reportante_nit"):
            return {"comparable": False, "reason": "Falta el NIT del informante. Vuelve a cargar y confirma el Excel original."}
        if not bank_issuer:
            return {"comparable": False, "reason": "Confirma el NIT del emisor en la página del soporte bancario."}
        if row["reportante_nit"] != bank_issuer:
            return {"comparable": False, "reason": "El NIT del informante en Exógena difiere del NIT del emisor del soporte bancario. Revisa el producto antes de comparar."}
        exogena = int(Decimal(row["valor"]) * 100)
        bank_value = int(bank["balance"]["value"])
        return {"comparable": True, "exogena": str(exogena), "bank": str(bank_value), "difference": str(abs(exogena-bank_value)), "cell": row["fuente"]["valor"], "sheet": row["fuente"]["hoja"], "report_id": report["id"], "bank_doc_id": docs["bank"]["id"], "bank_page": bank["balance"]["page"],
                "issuer_nit": bank_issuer, "issuer_cell": row["fuente"].get("reportante_nit"),
                "issuer_page": bank[ISSUER_FIELD]["page"], "usage": row.get("uso_sugerida"),
                "usage_cell": row["fuente"].get("uso_sugerida")}

    def snapshot(self, db, user, case_id):
        case, role, grant_id = self.read_case(db, user, case_id)
        rows = db.execute("SELECT * FROM docs WHERE case_id=? AND deleted=0 ORDER BY version DESC,created DESC", (case_id,)).fetchall()
        versions = [self.public_doc(db, row) for row in rows if row["kind"] not in ANNUAL_PRIVATE_KINDS]
        exogena = self.exogena_state(db, case_id)
        exo_current = exogena[0] if exogena else None
        current = {}
        for doc in versions:
            current.setdefault(doc["kind"], doc)
        exo_comparison = self.compare_exogena(case, exo_current, current)
        guided = None
        if role == "owner" and annual.supported(case):
            certificates = {}
            for row in rows:
                if row["kind"] in EMPLOYMENT_KINDS and row["kind"] not in certificates:
                    certificates[row["kind"]] = self.public_doc(db, row)
            profile = db.execute("SELECT employments FROM annual_profiles WHERE case_id=?", (case_id,)).fetchone()
            saved = db.execute("SELECT answers,revision FROM annual_tax_answers WHERE case_id=?", (case_id,)).fetchone()
            guided = annual.project(profile["employments"] if profile else None, certificates, case, exo_current,
                                    json.loads(saved["answers"]) if saved else {}, saved["revision"] if saved else 0, exo_comparison)
            receipt = next((row for row in rows if row["kind"] == FILING_RECEIPT), None)
            guided["receipt"] = self.public_doc(db, receipt) if receipt else None
        epoch = db.execute("SELECT token FROM exogena_epochs WHERE case_id=?", (case_id,)).fetchone()
        exo_revision = ((epoch["token"] if epoch else "legacy"), exo_current["id"] if exo_current else None, exo_current["confirmation"]["id"] if exo_current and exo_current["confirmation"] else 0) if epoch or exo_current else None
        pdf_revision = [(k, d["id"], d["sha"], d["revision_id"]) for k, d in sorted(current.items())]
        revision = digest(json.dumps(["emisor-v1", case["workflow"], pdf_revision, exo_revision]))
        comparison = self.compare(case, current)
        active = exo_comparison if case["workflow"] == "exogena" else comparison
        notes = [dict(r) for r in db.execute("SELECT n.*,rr.event_id AS response_to FROM notes n LEFT JOIN review_responses rr ON rr.note_id=n.id WHERE n.case_id=? ORDER BY n.created,n.id", (case_id,))]
        latest_proposal = db.execute("SELECT id FROM notes WHERE case_id=? AND kind='proposal' AND revision=? ORDER BY rowid DESC LIMIT 1", (case_id, revision)).fetchone()
        for note in notes:
            note["outdated"] = note["revision"] != revision
            note["superseded"] = bool(note["kind"] == "proposal" and not note["outdated"] and latest_proposal and note["id"] != latest_proposal["id"])
        review_revision = digest(json.dumps([revision, [(n["id"], n["kind"], n["text"], n["revision"]) for n in notes]]))
        reviews = []
        for row in db.execute("SELECT r.*,u.email AS author_email,a.revoked,f.request_id AS closes_request FROM review_events r JOIN users u ON u.id=r.author JOIN case_access a ON a.id=r.grant_id LEFT JOIN review_followup_closures f ON f.event_id=r.id WHERE r.case_id=? ORDER BY r.seq", (case_id,)):
            event = dict(row)
            event["sources"] = json.loads(event.pop("sources_json"))
            event["outdated"] = event["review_revision"] != review_revision
            event["access_revoked"] = event.pop("revoked") is not None
            reviews.append(event)
        decisive = {}
        latest_decision = {}
        for event in reviews:
            if event["kind"] in ("request", "conclusion", "followup"):
                latest_decision[event["grant_id"]] = event["id"]
            if not event["outdated"] and not event["access_revoked"] and event["kind"] in ("request", "conclusion"):
                decisive[event["grant_id"]] = event["kind"]
        for event in reviews:
            event["superseded"] = event["kind"] in ("request", "conclusion", "followup") and event["grant_id"] in latest_decision and latest_decision[event["grant_id"]] != event["id"]
        latest_by_grant = {}
        for event in reviews:
            if event["revision"] == revision and not event["access_revoked"] and event["kind"] in ("request", "conclusion", "followup"):
                latest_by_grant[event["grant_id"]] = event
        responses = {n["response_to"] for n in notes if n["kind"] == "response" and not n["outdated"] and n["response_to"]}
        active_clarifications = [event for event in latest_by_grant.values() if event["kind"] == "request" and event["id"] not in responses]
        answered_clarifications = [event for event in latest_by_grant.values() if event["kind"] == "request" and event["id"] in responses]
        my_answered = [{"id": e["id"], "text": e["text"]} for e in answered_clarifications if role == "reviewer" and e["grant_id"] == grant_id]
        for event in reviews:
            event["response_received"] = event in answered_clarifications
            event["response_pending"] = event in active_clarifications
        human_review = "no_iniciada"
        if active_clarifications:
            human_review = "requiere_aclaracion"
        elif answered_clarifications:
            human_review = "aclaracion_respondida"
        elif "conclusion" in decisive.values():
            human_review = "revision_acotada_registrada"
        elif reviews:
            human_review = "solo_registros_anteriores" if all(r["outdated"] or r["access_revoked"] for r in reviews) else "observaciones_registradas"
        access = []
        if role == "owner":
            access = [dict(row) for row in db.execute("SELECT a.id,u.email,a.created,a.revoked FROM case_access a JOIN users u ON u.id=a.reviewer WHERE a.case_id=? ORDER BY a.created,a.id", (case_id,))]
        prepared = active["comparable"] and any(n["kind"] == "proposal" and not n["outdated"] for n in notes)
        audit = [dict(r) for r in db.execute("SELECT event,resource,created FROM audit WHERE case_id=? ORDER BY id DESC LIMIT 50", (case_id,))]
        unresolved = list(comparison["blockers"]) if case["workflow"] == "draft" else []
        if case["workflow"] == "draft" and comparison["comparable"] and int(comparison["difference"]):
            unresolved.append("La diferencia de " + money(comparison["difference"]) + " sigue pendiente de explicación y revisión profesional.")
        if any(n["outdated"] for n in notes):
            unresolved.append("Hay contexto sobre evidencia anterior; revisar su vigencia antes de usarlo.")
        if (exo_current or case["workflow"] == "exogena") and not exo_comparison["comparable"]:
            unresolved.append("Información exógena: " + exo_comparison["reason"])
        elif exo_current and exo_comparison["comparable"] and int(exo_comparison["difference"]):
            unresolved.append("La diferencia entre el saldo exógeno y el soporte bancario requiere explicación; no se aplica una regla de redondeo.")
        if human_review == "no_iniciada":
            unresolved.append("La revisión profesional no ha comenzado. Preparado no significa aprobado ni presentado.")
        elif human_review == "requiere_aclaracion":
            unresolved.append("La persona revisora solicitó aclaración sobre la evidencia y el contexto actuales.")
        elif human_review == "aclaracion_respondida":
            unresolved.append("El titular respondió la aclaración; falta una nueva revisión de la persona revisora.")
            if "conclusion" in decisive.values():
                unresolved.append("Otra persona registró una revisión acotada vigente; no sustituye la revisión pendiente de quien solicitó la aclaración.")
        elif human_review == "solo_registros_anteriores":
            unresolved.append("Los registros de revisión son anteriores o su acceso fue revocado; no hay una revisión acotada vigente.")
        unresolved.append("No se ha aprobado ni presentado la declaración. La condición profesional del revisor no se verifica en este entorno local.")
        if role == "reviewer":
            case.pop("owner", None)
            versions = list(current.values())
            for doc in versions:
                doc["history"] = []
            audit = []
            notes = [{k: v for k, v in n.items() if k not in ("author",)} for n in notes if n["kind"] != "request"]
            for event in reviews:
                event["author_email"] = "Tú (persona revisora)" if event["author"] == user else "Otra persona revisora"
                event.pop("author", None)
                event.pop("grant_id", None)
                current_ids = {d["id"] for d in versions} | ({exo_current["id"]} if exo_current else set())
                for source in event["sources"]:
                    if source["id"] not in current_ids:
                        source["fields"] = None
                        if source["kind"] == "exogena":
                            source["balance"] = None
                            source["cell"] = None
            # A shared reviewer receives only the selected row, never the full
            # workbook or historical rows from earlier versions.
            exogena = [dict(exo_current)] if exo_current else []
            if exogena:
                extracted = dict(exogena[0]["extracted"])
                confirmed_row = exogena[0]["confirmation"]["row_number"] if exogena[0]["confirmation"] else None
                extracted["registros"] = [r for r in extracted["registros"] if r["fuente"]["fila"] == confirmed_row]
                exogena[0]["extracted"] = extracted
        return {"case": case, "documents": list(current.values()), "versions": versions, "revision": revision,
                "comparison": comparison, "active_comparable": active["comparable"], "notes": notes, "prepared": prepared, "audit": audit,
                "human_review": human_review, "filing": "no_presentada", "unresolved": unresolved,
                "role": role, "grant_id": grant_id, "access": access, "reviews": reviews, "review_revision": review_revision,
                "exogena_reports": exogena, "exogena_comparison": exo_comparison, "annual": guided,
                "active_clarifications": [{"id": e["id"], "text": e["text"]} for e in active_clarifications], "my_answered_clarifications": my_answered}

    def compare(self, case, docs):
        blockers = []
        for kind in ("draft", "bank"):
            if kind not in docs:
                blockers.append("Falta el anexo del borrador." if kind == "draft" else "Falta el certificado bancario.")
            elif not docs[kind]["confirmed"]:
                blockers.append("Confirma los campos del anexo del borrador." if kind == "draft" else "Confirma los campos del certificado.")
        if blockers:
            return {"comparable": False, "blockers": blockers, "difference": None}
        draft, bank = [docs[k]["confirmed"] for k in ("draft", "bank")]
        for name, values in (("Borrador", draft), ("Certificado", bank)):
            if values["identity"]["value"] != case["identity"]:
                blockers.append(name + ": la identificación no coincide con el caso.")
            if values["year"]["value"] != case["year"]:
                blockers.append(name + ": el año no coincide con el caso.")
            if values["date"]["value"] != case["year"] + "-12-31":
                blockers.append(name + ": se requiere saldo al 31 de diciembre del año del caso.")
            if values["ownership"]["value"] != "100%":
                blockers.append(name + ": titularidad parcial fuera del alcance de este corte.")
            if values["concept"]["value"] != "saldo_cuenta":
                blockers.append(name + ": el concepto no es un saldo individual de cuenta.")
            if values["currency"]["value"] != "COP":
                blockers.append(name + ": moneda distinta de COP.")
        if draft["account"]["value"] != bank["account"]["value"]:
            blockers.append("Los números completos de cuenta son distintos. No se comparan.")
        issuers = [source.get(ISSUER_FIELD, {}).get("value") for source in (draft, bank)]
        if not all(issuers):
            blockers.append("Confirma el NIT de la entidad de la cuenta en ambas fuentes.")
        elif issuers[0] != issuers[1]:
            blockers.append("Las dos fuentes identifican emisores distintos. No se comparan.")
        if blockers:
            return {"comparable": False, "blockers": blockers, "difference": None}
        amounts = [v["balance"]["value"] for v in (draft, bank)]
        difference = str(abs(int(amounts[0]) - int(amounts[1])))
        return {"comparable": True, "blockers": [], "draft": amounts[0], "bank": amounts[1], "difference": difference,
                "account": draft["account"]["value"], "issuer_nit": issuers[0], "status": "valores_distintos" if int(difference) else "sin_diferencia_acotada"}

    def confirm(self, db, user, doc_id, fields, expected_revision=None):
        doc = self.own_doc(db, user, doc_id)
        if doc["kind"] == FILING_RECEIPT:
            raise ValueError("La constancia se guarda como archivo aportado por ti.")
        current = db.execute("SELECT id FROM docs WHERE case_id=? AND kind=? AND deleted=0 ORDER BY version DESC LIMIT 1", (doc["case_id"], doc["kind"])).fetchone()
        if current["id"] != doc_id:
            raise ValueError("Esta versión ya no es actual. Confirma la versión nueva.")
        previous = db.execute("SELECT id,values_json FROM revisions WHERE doc_id=? ORDER BY id DESC LIMIT 1", (doc_id,)).fetchone()
        if expected_revision is not None and expected_revision != (previous["id"] if previous else 0):
            raise ValueError("La confirmación cambió en otra ventana. Actualiza la evidencia antes de guardar; tus cambios aún no se guardaron.")
        extracted = json.loads(doc["extracted"])
        employment = doc["kind"] in EMPLOYMENT_KINDS
        required = EMPLOYMENT_LABELS.keys() if employment else LABELS.keys()
        optional = EMPLOYMENT_TAX_LABELS.keys() if employment else {ISSUER_FIELD}
        if not isinstance(fields, dict) or not required <= fields.keys() or fields.keys() - required - optional:
            raise ValueError("Confirma todos los campos; un dato ausente no es cero.")
        confirmed = {}
        for key, f in fields.items():
            if not isinstance(f, dict) or not isinstance(f.get("value"), str):
                raise ValueError("Campo no válido.")
            if key in optional and not f["value"].strip():
                continue
            value = normalize(key, f["value"])
            import re
            if not re.fullmatch(r"\d+", str(f.get("page", ""))):
                raise ValueError("Indica un número entero de página.")
            page = int(f["page"])
            if not 1 <= page <= len(extracted["pages"]):
                raise ValueError("Indica una página de fuente existente.")
            original = extracted["fields"].get(key, {"value": None, "page": None})
            reason = str(f.get("reason", "")).strip()
            if value == original["value"] and page == original["page"]:
                reason = ""
            if (value != original["value"] or page != original["page"]) and len(reason) < 5:
                raise ValueError("Explica cada corrección o transcripción (mínimo 5 caracteres).")
            if len(reason) > 500:
                raise ValueError("Motivo demasiado largo.")
            confirmed[key] = {"value": value, "entered": f["value"], "page": page, "reason": reason,
                              "method": "confirmado_usuario" if value == original["value"] and page == original["page"] else "corregido_usuario"}
        old_fields = json.loads(previous["values_json"]) if previous else {}
        for key in optional:
            if key in old_fields and key not in fields:
                confirmed[key] = old_fields[key]
        if employment:
            case = self.own_case(db, user, doc["case_id"])
            if confirmed["identity"]["value"] != case["identity"] or confirmed["year"]["value"] != case["year"]:
                raise ValueError("El certificado debe corresponder al titular y al año de este caso.")
            if "gross" in confirmed:
                gross = int(confirmed["gross"]["value"])
                amounts = {key: int(confirmed.get(key, {}).get("value", 0)) for key in ("wages", "withholding", "health", "pension")}
                if max(amounts["wages"], amounts["withholding"], amounts["health"] + amounts["pension"]) > gross:
                    raise ValueError("El total de ingresos brutos es menor que alguno de los datos del certificado. Revisa las cifras.")
        if previous and old_fields == confirmed:
            return confirmed  # A repeated identical confirmation is not new evidence.
        db.execute("INSERT INTO revisions(doc_id,values_json,author,created) VALUES(?,?,?,?)", (doc_id, json.dumps(confirmed), user, int(time.time())))
        self.audit(db, user, "campos_confirmados", doc_id, doc["case_id"])
        return confirmed

    def report(self, snap, packaged=False):
        e = lambda value: html.escape(str(value))
        comp = snap["comparison"]
        review_labels = {"no_iniciada": "no iniciada", "requiere_aclaracion": "requiere aclaración", "aclaracion_respondida": "aclaración respondida, pendiente de nueva revisión", "revision_acotada_registrada": "revisión acotada registrada", "solo_registros_anteriores": "sin revisión vigente: registros anteriores", "observaciones_registradas": "observaciones registradas"}
        parts = ["<!doctype html><html lang='es-CO'><meta charset='utf-8'><title>Informe preliminar · Renta Clara</title>",
                 "<style>body{font:16px/1.6 system-ui;color:#173f3d;max-width:900px;margin:40px auto;padding:20px}h1,h2{line-height:1.2}table{border-collapse:collapse;width:100%}td,th{border:1px solid #ccc;padding:10px;text-align:left}small{font-size:13px}pre{white-space:pre-wrap} @media print{a{color:inherit}}</style>",
                 "<h1>Informe preliminar de revisión</h1><p>No es una declaración ni una liquidación tributaria. No acredita autenticidad de documentos, aprobación profesional o presentación.</p>",
                 f"<p>Caso: {e(snap['case']['label'])} · Año {e(snap['case']['year'])} · Identificación {e(snap['case']['identity'])}</p>",
                 f"<p>Generado: {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}<br>Revisión de evidencia: <small>{e(snap['revision'])}</small></p>",
                 f"<h2>Preparación y revisión</h2><p>{'Propuesta guardada para esta evidencia.' if snap['prepared'] else 'Sin propuesta vigente preparada.'} Revisión humana: {review_labels[snap['human_review']]}. Declaración: no presentada.</p>"]
        if snap["case"]["workflow"] == "draft":
            parts.append("<h2>Anexo del borrador y certificado</h2>")
            if comp["comparable"]:
                parts.append(f"<p>Cuenta {e(comp['account'])}. NIT de la entidad {e(comp['issuer_nit'])}. Borrador: {money(comp['draft'])}. Certificado: {money(comp['bank'])}. Diferencia: {money(comp['difference'])}. Una diferencia no confirma un error tributario; igualdad no implica aprobación.</p>")
            else:
                parts.extend("<p>" + e(b) + "</p>" for b in comp["blockers"])
        if snap["exogena_reports"]:
            exo = snap["exogena_reports"][0]
            comparison = snap["exogena_comparison"]
            link = f"<a href='/api/exogena/{exo['id']}/file'>Abrir Excel original</a> · " if not packaged and snap["role"] == "owner" else ""
            parts.append(f"<h2>Información exógena · versión {exo['version']}</h2><p>{link}SHA-256: <small>{e(exo['sha'])}</small></p>")
            if packaged:
                parts.append("<p>El Excel original completo no está incluido; la referencia de celda identifica la fila confirmada.</p>")
            if comparison["comparable"]:
                parts.append(f"<p>DIAN: {money(comparison['exogena'])} · {e(comparison['sheet'])}!{e(comparison['cell'])}. Soporte bancario: {money(comparison['bank'])} · página {comparison['bank_page']}. Diferencia aritmética: {money(comparison['difference'])}. No se aplica una regla de redondeo ni se confirma un error tributario.</p>")
                parts.append(f"<p>NIT de la entidad: {e(comparison['issuer_nit'])} · Exógena {e(comparison['sheet'])}!{e(comparison['issuer_cell'])} · soporte página {comparison['issuer_page']}.</p>")
            else:
                parts.append(f"<p>{e(comparison['reason'])}</p>")
            if exo["confirmation"]:
                row = next((r for r in exo["extracted"]["registros"] if r["fuente"]["fila"] == exo["confirmation"]["row_number"]), None)
                if row and row.get("uso_sugerida"):
                    parts.append(f"<p>Uso informado en la declaración sugerida: {e(row['uso_sugerida'])} · {e(row['fuente']['hoja'])}!{e(row['fuente']['uso_sugerida'])}.</p>")
            parts.append("<p>" + ("La fila y el alcance fueron seleccionados por el titular. " if exo["confirmation"] else "El titular aún no ha confirmado una fila. ") + "El reporte de terceros no verifica la autenticidad ni la corrección de las cifras.</p>")
        parts.append("<h2>Asuntos sin resolver</h2><ul>" + "".join("<li>" + e(item) + "</li>" for item in snap["unresolved"]) + "</ul>")
        for doc in snap["documents"]:
            link = f"originales/{doc['id']}.pdf" if packaged else f"/api/documents/{doc['id']}/file"
            link_label = "Abrir original incluido" if packaged else "Abrir original privado (requiere sesión)"
            parts.append(f"<h2>{e(doc['name'])} · versión {doc['version']}</h2><p>SHA-256: <small>{doc['sha']}</small></p><p><a href='{link}'>{link_label}</a> · Original incluido en originales/{doc['id']}.pdf en el paquete.</p><table><tr><th>Campo</th><th>Original extraído</th><th>Confirmación / fuente</th></tr>")
            for key, label in {**LABELS, ISSUER_FIELD: ISSUER_LABEL}.items():
                original = doc["extracted"]["fields"].get(key, {"raw": "", "page": None, "method": "no_detectado"})
                confirmed = (doc["confirmed"] or {}).get(key)
                raw = original["raw"] or "No detectado"
                detail = "Sin confirmar" if not confirmed else f"{money(confirmed['value']) if key == 'balance' else confirmed['value']} · página {confirmed['page']} · {confirmed['method']} · {confirmed['reason']}"
                parts.append(f"<tr><td>{label}</td><td>{e(raw)} · página {e(original['page'])} · {e(original['method'])}</td><td>{e(detail)}</td></tr>")
            parts.append("</table>")
        parts.append("<h2>Contexto y preguntas pendientes</h2>")
        if not snap["notes"]:
            parts.append("<p>Sin contexto guardado. Pedir revisión profesional de las diferencias y del alcance tributario.</p>")
        for note in snap["notes"]:
            if note["kind"] == "request":
                continue
            label = {"note": "Nota de contexto", "request": "Solicitud de información — no enviada", "proposal": "Propuesta para revisión profesional", "response": "Respuesta del titular a una aclaración"}[note["kind"]]
            parts.append(f"<h3>{label}{' · evidencia anterior' if note['outdated'] else ' · sustituida por una propuesta posterior' if note['superseded'] else ''}</h3><small>Guardada por el titular · {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime(note['created']))}</small><pre>{e(note['text'])}</pre>")
        parts.append("<h2>Registros de la persona revisora</h2><p>Revisión limitada a los soportes y contexto señalados. No acredita condición profesional, autenticidad documental, aprobación tributaria ni presentación. Una solicitud de aclaración no es una conclusión.</p>")
        if not snap["reviews"]:
            parts.append("<p>No hay registros de otra cuenta revisora.</p>")
        for event in snap["reviews"]:
            state = ("Solicitud pendiente de respuesta" if event.get("response_pending") else "Aclaración respondida · pendiente de nueva revisión" if event.get("response_received") else ("Evidencia o contexto anterior" if event["outdated"] else "Evidencia y contexto actuales"))
            if event["access_revoked"]:
                state += " · acceso revocado, registro histórico"
            if event["superseded"]:
                state += " · sustituido por un registro posterior de la misma persona"
            label = {"comment": "Observación", "request": "Solicitud de aclaración", "conclusion": "Revisión acotada registrada", "followup": "Seguimiento de aclaración cerrado"}[event["kind"]]
            source_details = []
            for source in event["sources"]:
                balance = (source.get("fields") or {}).get("balance")
                current_ids = {d["id"] for d in snap["documents"]} | ({snap["exogena_reports"][0]["id"]} if snap["exogena_reports"] else set())
                if source["id"] not in current_ids:
                    amount = "versión anterior; importe excluido del informe"
                else:
                    amount = (f"saldo {money(source['balance'])}, celda {source['cell']}" if source.get("balance") is not None else "sin saldo comparable al registrar") if source.get("kind") == "exogena" else (f"saldo {money(balance['value'])}, página {balance['page']}" if balance else "sin saldo confirmado al registrar")
                source_details.append(f"{source['id']} v{source['version']} ({amount}; confirmación {source['revision_id']}, SHA-256 {source['sha']})")
            sources = "; ".join(source_details)
            parts.append(f"<h3>{label} · {state}</h3><p>Autor: Persona revisora · {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime(event['created']))}</p><pre>{e(event['text'])}</pre><small>Revisión de evidencia: {e(event['revision'])}<br>Revisión de contexto: {e(event['review_revision'])}<br>Fuentes: {e(sources)}</small>")
        if snap["reviews"]:
            parts.append("<p>Las cifras y páginas de estos registros corresponden al momento de la revisión. El paquete incluye solo los originales actuales, no las versiones históricas mencionadas aquí.</p>")
        parts.append("<h2>Límites</h2><p>Solo relación uno-a-uno de saldo de cuenta COP, titularidad 100 %, mismo titular y cierre anual. Sin interpretación DIAN 210, OCR, IA ni conexión DIAN. Campos confirmados por el titular; la revisión acotada, si existe, es declarada por otra cuenta local cuya condición profesional no se verifica.</p></html>")
        return "".join(parts).encode()

    def package(self, snap):
        result = io.BytesIO()
        with zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("informe-preliminar.html", self.report(snap, packaged=True))
            # Explicit export schema: never serialize internal snapshots, account
            # access lists, historical documents or unselected DIAN rows.
            manifest = {k: snap[k] for k in ("revision", "review_revision", "prepared", "comparison", "unresolved", "human_review", "filing", "exogena_comparison")}
            manifest["case"] = {k: snap["case"][k] for k in ("label", "year", "identity", "workflow")}
            manifest["documents"] = [{k: doc[k] for k in ("id", "kind", "version", "name", "sha", "confirmed")} for doc in snap["documents"]]
            manifest["notes"] = [{k: note[k] for k in ("kind", "text", "outdated", "superseded", "created", "response_to")} for note in snap["notes"] if note["kind"] != "request"]
            manifest["reviews"] = [{**{k: event[k] for k in ("id", "kind", "text", "outdated", "response_received", "response_pending", "access_revoked", "superseded", "created", "review_revision", "closes_request")}, "sources": [{k: source[k] for k in ("kind", "version", "sha", "revision_id")} for source in event["sources"]]} for event in snap["reviews"]]
            manifest["exogena_reports"] = []
            if snap["exogena_reports"]:
                report = snap["exogena_reports"][0]
                selected = report["confirmation"]["row_number"] if report["confirmation"] else None
                manifest["exogena_reports"] = [{"version": report["version"], "sha": report["sha"], "confirmation": report["confirmation"], "registros": [r for r in report["extracted"]["registros"] if r["fuente"]["fila"] == selected]}]
            archive.writestr("manifiesto.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            for doc in snap["documents"]:
                archive.write(self.root / "files" / doc["id"] / "original.pdf", f"originales/{doc['id']}.pdf")
        return result.getvalue()
