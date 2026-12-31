import base64
import copy
import hashlib
import hmac
import json
import os
import queue
import re
import secrets
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote, urlparse

import requests
from requests.adapters import HTTPAdapter
from flask import Flask, Response, jsonify, redirect, render_template, request, send_from_directory, session, stream_with_context
from flask.json.provider import DefaultJSONProvider
from flask_cors import CORS
from werkzeug.middleware.proxy_fix import ProxyFix


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
WORKSPACE_ROOT_DIR = os.path.dirname(BASE_DIR)

# ===========================================================================
# Integrated Unified Identity, QR Association & Env Sync Engine (taaraa_identity)
# ===========================================================================
def _build_embedded_taaraa_identity():
    import types as _types


    import hashlib
    import json
    import os
    import random
    import re
    import uuid
    from datetime import datetime, timedelta, timezone
    from pathlib import Path
    from typing import Any
    from urllib.parse import parse_qs, urlparse

    _MODULE_DIR = Path(__file__).resolve().parent
    if (_MODULE_DIR / "Agency Brand").is_dir():
        WORKSPACE_ROOT = _MODULE_DIR
        MASTER_ENV_PATH = _MODULE_DIR / "Agency Brand" / ".env"
    elif (_MODULE_DIR.parent / "Agency Brand").is_dir():
        WORKSPACE_ROOT = _MODULE_DIR.parent
        MASTER_ENV_PATH = _MODULE_DIR.parent / "Agency Brand" / ".env"
    else:
        WORKSPACE_ROOT = _MODULE_DIR
        MASTER_ENV_PATH = _MODULE_DIR / ".env"

    SHARED_ENV_KEYS = (
        "SUPABASE_URL",
        "SUPABASE_PUBLISHABLE_KEY",
        "SUPABASE_SECRET_KEY",
        "SUPABASE_JWKS_URL",
        "SUPABASE_BUCKET",
        "SUPABASE_PUBLIC_BASE",
        "SUPABASE_STORAGE_MODE",
        "SUPABASE_DB_TABLE",
        "SUPABASE_MIRROR_TO_BUCKET",
        "OPENAI_API_KEY",
        "IMAGE_REQUEST_API_KEY",
    )

    ROLE_ORDER = ("fabricator", "printer", "logistics", "installer", "proof-runner")

    STAKEHOLDER_PREFIX_BY_ROLE = {
        "agency": "AGY",
        "fabricator": "FAB",
        "printer": "PRN",
        "logistics": "LOG",
        "installer": "INS",
        "proof-runner": "PRF",
    }

    ROLE_LABELS = {
        "agency": "Agency",
        "fabricator": "Fabricator",
        "printer": "Printer",
        "logistics": "Logistics",
        "installer": "Installer",
        "proof-runner": "Proof Runner",
    }

    DEFAULT_QR_DEVICE_ID = "RZMT001"
    DEFAULT_QR_URL_ALIAS = "https://q.me-qr.com/fscso6sw"

    IDENTITY_REGISTRY_RECORDS_PATH = "records/identity_registry.json"
    IDENTITY_REGISTRY_JSONDB_PATH = "json_db/identity_registry.json"
    QR_LOGS_RECORDS_PATH = "records/qr_activation_logs.json"
    QR_LOGS_JSONDB_PATH = "json_db/qr_activation_logs.json"


    def utc_now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()


    def supabase_auth_headers(api_key: str, extra: dict[str, str] | None = None) -> dict[str, str]:
        """
        Build Supabase REST & Storage auth headers (`apikey` + `Authorization: Bearer`).
        Note: Supabase Storage endpoints explicitly require the `Authorization` header.
        """
        key = (api_key or "").strip()
        headers: dict[str, str] = {}
        if key:
            headers["apikey"] = key
            headers["Authorization"] = f"Bearer {key}"
        if extra:
            headers.update(extra)
        return headers


    def _parse_env_file(path: Path) -> dict[str, str]:
        values: dict[str, str] = {}
        if not path.exists():
            return values
        try:
            for raw_line in path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key:
                    values[key] = val
        except Exception:
            pass
        return values


    def load_unified_env(module_env_path: Path | str | None = None, default_port: int | None = None) -> dict[str, str]:
        """
        Load Agency Brand/.env FIRST as the single source of truth for Supabase DB,
        Storage, OpenAI, and Image Request keys, then load module-specific overrides
        (PORT, peer URLs, BOARD_ID, QR_ACTIVATION_*) without overriding shared DB keys.
        """
        loaded: dict[str, str] = {}
        master_vals = _parse_env_file(MASTER_ENV_PATH)
        for k, v in master_vals.items():
            if k == "PORT":
                continue
            if k in SHARED_ENV_KEYS:
                if v:
                    os.environ[k] = v
                    loaded[k] = v
            elif v:
                os.environ.setdefault(k, v)
                loaded.setdefault(k, v)

        if module_env_path:
            mod_vals = _parse_env_file(Path(module_env_path))
            for k, v in mod_vals.items():
                if k in SHARED_ENV_KEYS and k in master_vals and master_vals[k]:
                    # Keep master DB/shared config authoritative
                    continue
                if k == "PORT":
                    if v:
                        os.environ["PORT"] = v
                        loaded["PORT"] = v
                elif v or k not in os.environ:
                    os.environ[k] = v
                    loaded[k] = v

        if default_port is not None and not os.environ.get("PORT"):
            os.environ["PORT"] = str(default_port)
            loaded["PORT"] = str(default_port)

        # Ensure standard cross-module URLs exist
        os.environ.setdefault("MAIN_APP_URL", "http://127.0.0.1:5000")
        os.environ.setdefault("BOARD_SITE_URL", "http://127.0.0.1:5001")
        os.environ.setdefault("STAKEHOLDERS_APP_URL", "http://127.0.0.1:5002")
        os.environ.setdefault("PROOF_RUNNER_URL", "http://127.0.0.1:5003")
        return loaded


    def normalize_id(value: Any) -> str:
        return re.sub(r"\s+", "", str(value or "").strip()).upper()


    def canonical_role(role: Any) -> str:
        r = str(role or "").strip().lower().replace("_", "-").replace(" ", "-")
        aliases = {
            "fab": "fabricator",
            "fabricators": "fabricator",
            "print": "printer",
            "printers": "printer",
            "prn": "printer",
            "log": "logistics",
            "logistic": "logistics",
            "inst": "installer",
            "installers": "installer",
            "ins": "installer",
            "proof": "proof-runner",
            "proofrunner": "proof-runner",
            "proof-runners": "proof-runner",
            "prf": "proof-runner",
            "agency": "agency",
        }
        return aliases.get(r, r)


    def canonical_job_code(campaign_id: Any, existing_job_code: Any = "") -> str:
        cid = str(campaign_id or "").strip().upper()
        if cid:
            tail = cid[4:] if cid.startswith("CMP-") else cid
            tail = re.sub(r"^JOB-", "", tail)
            return f"JOB-{tail}"
        raw = str(existing_job_code or "").strip().upper()
        if raw:
            raw = re.sub(r"^JOB-(?:FAB|PRN|LOG|INS|PRF|CMP)-", "JOB-", raw)
            return raw if raw.startswith("JOB-") else f"JOB-{raw}"
        return f"JOB-{uuid.uuid4().hex[:8].upper()}"


    def generate_permanent_agency_id(existing_ids: set[str] | list[str] | None = None) -> str:
        taken = {normalize_id(x) for x in (existing_ids or []) if x}
        for _ in range(50):
            candidate = f"AGY-{random.randint(1000, 9999)}-{random.randint(1000, 9999)}"
            if candidate not in taken:
                return candidate
        return f"AGY-{uuid.uuid4().hex[:4].upper()}-{uuid.uuid4().hex[:4].upper()}"


    def generate_stakeholder_id(role: str = "agency", existing_ids: set[str] | list[str] | None = None) -> str:
        r = canonical_role(role) or "agency"
        prefix = STAKEHOLDER_PREFIX_BY_ROLE.get(r, "STK")
        taken = {normalize_id(x) for x in (existing_ids or []) if x}
        for _ in range(80):
            candidate = f"STK-{prefix}-{random.randint(10000, 99999)}"
            if candidate not in taken:
                return candidate
        return f"STK-{prefix}-{uuid.uuid4().hex[:5].upper()}"


    def generate_campaign_id(existing_ids: set[str] | list[str] | None = None) -> str:
        taken = {normalize_id(x) for x in (existing_ids or []) if x}
        for _ in range(50):
            candidate = f"CMP-{uuid.uuid4().hex[:8].upper()}"
            if candidate not in taken:
                return candidate
        return f"CMP-{uuid.uuid4().hex[:8].upper()}"


    def generate_qr_id(campaign_id: str, device_id: str = DEFAULT_QR_DEVICE_ID) -> str:
        cid = normalize_id(campaign_id)
        tail = cid[4:] if cid.startswith("CMP-") else (cid or uuid.uuid4().hex[:8].upper())
        dev = normalize_id(device_id) or DEFAULT_QR_DEVICE_ID
        return f"QR-{dev}-{tail}"


    def build_qr_payload(
        *,
        agency_id: str,
        campaign_id: str,
        stakeholder_id: str = "",
        agency_stakeholder_id: str = "",
        device_id: str = DEFAULT_QR_DEVICE_ID,
        qr_id: str = "",
    ) -> str:
        """Compact human-readable + machine-parseable QR payload string."""
        dev = normalize_id(device_id) or DEFAULT_QR_DEVICE_ID
        cid = normalize_id(campaign_id)
        aid = normalize_id(agency_id)
        sid = normalize_id(stakeholder_id)
        asid = normalize_id(agency_stakeholder_id)
        qid = normalize_id(qr_id) or generate_qr_id(cid, dev)
        parts = [f"TAARAA", f"QR:{qid}", f"DEV:{dev}"]
        if aid:
            parts.append(f"AGY:{aid}")
        if cid:
            parts.append(f"CMP:{cid}")
        if sid:
            parts.append(f"STK:{sid}")
        if asid:
            parts.append(f"ASTK:{asid}")
        return "|".join(parts)


    def parse_qr_payload(raw_qr: Any) -> dict[str, str]:
        """
        Parse any scanned QR value:
          - Structured Taara OS payload: TAARAA|QR:...|DEV:RZMT001|AGY:AGY-...|CMP:CMP-...|STK:STK-PRF-...
          - JSON payload: {"device_id":"RZMT001","agencyId":"...","campaignId":"...","stakeholderId":"..."}
          - URL with query params or Me-QR hardware alias (https://q.me-qr.com/fscso6sw -> RZMT001)
          - Plain device ID (RZMT001)
        """
        raw = str(raw_qr or "").strip()
        out = {
            "raw": raw,
            "qrId": "",
            "deviceId": "",
            "agencyId": "",
            "campaignId": "",
            "stakeholderId": "",
            "agencyStakeholderId": "",
        }
        if not raw:
            return out

        # 1. Structured pipe format
        if raw.upper().startswith("TAARAA|"):
            for seg in raw.split("|")[1:]:
                if ":" not in seg:
                    continue
                k, v = seg.split(":", 1)
                ku = k.strip().upper()
                vu = normalize_id(v)
                if ku in ("QR", "QRID", "QR_ID"):
                    out["qrId"] = vu
                elif ku in ("DEV", "DEVICE", "DEVICE_ID", "BOARD"):
                    out["deviceId"] = vu
                elif ku in ("AGY", "AGENCY", "AGENCY_ID", "AGENCYID"):
                    out["agencyId"] = vu
                elif ku in ("CMP", "CAMPAIGN", "CAMPAIGN_ID", "CAMPAIGNID"):
                    out["campaignId"] = vu
                elif ku in ("STK", "STAKEHOLDER", "STAKEHOLDER_ID", "STAKEHOLDERID"):
                    out["stakeholderId"] = vu
                elif ku in ("ASTK", "AGENCY_STK", "AGENCY_STAKEHOLDER_ID"):
                    out["agencyStakeholderId"] = vu
            return out

        # 2. JSON format
        if raw.startswith("{") and raw.endswith("}"):
            try:
                obj = json.loads(raw)
                if isinstance(obj, dict):
                    out["qrId"] = normalize_id(obj.get("qrId") or obj.get("qr_id") or "")
                    out["deviceId"] = normalize_id(
                        obj.get("device_id") or obj.get("deviceId") or obj.get("box_id") or obj.get("id") or ""
                    )
                    out["agencyId"] = normalize_id(obj.get("agencyId") or obj.get("agency_id") or obj.get("agencyCode") or "")
                    out["campaignId"] = normalize_id(obj.get("campaignId") or obj.get("campaign_id") or "")
                    out["stakeholderId"] = normalize_id(
                        obj.get("stakeholderId") or obj.get("stakeholder_id") or obj.get("nizamId") or ""
                    )
                    out["agencyStakeholderId"] = normalize_id(obj.get("agencyStakeholderId") or "")
                    return out
            except Exception:
                pass

        # 3. URL query params & hardware Me-QR alias
        low = raw.lower()
        if "q.me-qr.com/fscso6sw" in low or low.strip("/") == "fscso6sw":
            out["deviceId"] = DEFAULT_QR_DEVICE_ID
            return out

        if low.startswith("http://") or low.startswith("https://"):
            try:
                parsed = urlparse(raw)
                qs = parse_qs(parsed.query)
                for key in ("device_id", "deviceId", "device", "box", "id"):
                    if qs.get(key):
                        out["deviceId"] = normalize_id(qs[key][0])
                        break
                for key in ("agencyId", "agency_id", "agencyCode"):
                    if qs.get(key):
                        out["agencyId"] = normalize_id(qs[key][0])
                        break
                for key in ("campaignId", "campaign_id", "cid"):
                    if qs.get(key):
                        out["campaignId"] = normalize_id(qs[key][0])
                        break
                for key in ("stakeholderId", "stakeholder_id", "stk"):
                    if qs.get(key):
                        out["stakeholderId"] = normalize_id(qs[key][0])
                        break
                for key in ("qrId", "qr_id"):
                    if qs.get(key):
                        out["qrId"] = normalize_id(qs[key][0])
                        break
            except Exception:
                pass

        # 4. Regex fallback for device ID / CMP / AGY / STK anywhere in raw text
        if not out["deviceId"]:
            m = re.search(r"\b(RZMT[A-Z0-9_-]{2,})\b", raw, flags=re.IGNORECASE)
            if m:
                out["deviceId"] = normalize_id(m.group(1))
        if not out["campaignId"]:
            m = re.search(r"\b(CMP-[A-Z0-9_-]{3,})\b", raw, flags=re.IGNORECASE)
            if m:
                out["campaignId"] = normalize_id(m.group(1))
        if not out["agencyId"]:
            m = re.search(r"\b((?:NIZAM-)?AGY-[A-Z0-9-]{4,})\b", raw, flags=re.IGNORECASE)
            if m:
                out["agencyId"] = normalize_id(m.group(1))
        if not out["stakeholderId"]:
            m = re.search(r"\b(STK-[A-Z]{2,4}-[A-Z0-9]{4,})\b", raw, flags=re.IGNORECASE)
            if m:
                out["stakeholderId"] = normalize_id(m.group(1))
        return out


    def empty_identity_registry() -> dict[str, Any]:
        return {
            "version": 1,
            "agencies": {},       # agencyId -> {agencyId, agencyStakeholderId, name, email, ...}
            "stakeholders": {},   # stakeholderId -> {stakeholderId, role, email, businessName, agencyId, agencyName, campaignIds: [...]}
            "campaigns": {},      # campaignId -> {campaignId, jobCode, name, brand, agencyId, agencyName, agencyStakeholderId, stakeholderLinks: {...}, qrBinding: {...}, matchStatus: ...}
            "qrBindings": {},     # qrId or campaignId -> {qrId, deviceId, qrCode, qrPayload, agencyId, campaignId, stakeholderId, verified, matchStatus, lastScanAt, capturedImageUrl}
            "updatedAt": utc_now_iso(),
        }


    def ensure_agency_record_ids(account: dict[str, Any], existing_agency_ids: set[str], existing_stk_ids: set[str]) -> dict[str, Any]:
        """Ensure an agency account has both a permanent Agency ID and an Agency Stakeholder ID."""
        acc = dict(account or {})
        agency_profile = dict(acc.get("agency") or {})

        agency_id = normalize_id(
            acc.get("agencyId")
            or acc.get("code")
            or agency_profile.get("agencyId")
            or agency_profile.get("code")
            or agency_profile.get("nizamId")
        )
        if not agency_id:
            agency_id = generate_permanent_agency_id(existing_agency_ids)
        existing_agency_ids.add(agency_id)

        agency_stk_id = normalize_id(
            acc.get("agencyStakeholderId")
            or acc.get("stakeholderId")
            or agency_profile.get("agencyStakeholderId")
            or agency_profile.get("stakeholderId")
        )
        if not agency_stk_id or not agency_stk_id.startswith("STK-"):
            # Deterministic stable ID for legacy agency accounts lacking agencyStakeholderId
            seed = f"AGY_STK:{agency_id}"
            num = 10000 + (int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:8], 16) % 90000)
            agency_stk_id = f"STK-AGY-{num}"
            if agency_stk_id in existing_stk_ids:
                agency_stk_id = generate_stakeholder_id("agency", existing_stk_ids)
        existing_stk_ids.add(agency_stk_id)

        acc["agencyId"] = agency_id
        acc["code"] = agency_id
        acc["agencyStakeholderId"] = agency_stk_id
        acc["stakeholderId"] = agency_stk_id

        agency_profile["agencyId"] = agency_id
        agency_profile["code"] = agency_id
        agency_profile["nizamId"] = agency_id
        agency_profile["agencyStakeholderId"] = agency_stk_id
        agency_profile["stakeholderId"] = agency_stk_id
        acc["agency"] = agency_profile
        return acc


    def ensure_stakeholder_user_ids(user: dict[str, Any], existing_stk_ids: set[str]) -> dict[str, Any]:
        """Ensure a stakeholder account has a permanent STK-<ROLE>-XXXXX ID and agency link fields."""
        u = dict(user or {})
        role = canonical_role(u.get("role") or "printer")
        if role not in ROLE_ORDER:
            role = "printer"
        sid = normalize_id(u.get("stakeholderId") or "")
        if not sid or not sid.startswith("STK-"):
            # Check if nizamId is already a STK-* id
            nid = normalize_id(u.get("nizamId") or "")
            if nid.startswith("STK-"):
                sid = nid
            else:
                # Deterministic stable ID for legacy stakeholder records lacking stakeholderId
                prefix = STAKEHOLDER_PREFIX_BY_ROLE.get(role, "STK")
                seed = f"STK:{role}:{str(u.get('email') or nid or u.get('businessName') or '').strip().lower()}"
                num = 10000 + (int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:8], 16) % 90000)
                sid = f"STK-{prefix}-{num}"
                if sid in existing_stk_ids:
                    sid = generate_stakeholder_id(role, existing_stk_ids)
        existing_stk_ids.add(sid)

        u["role"] = role
        u["stakeholderId"] = sid
        if not u.get("nizamId"):
            u["nizamId"] = sid
        u["agencyId"] = normalize_id(u.get("agencyId") or u.get("agencyCode") or "")
        u["agencyCode"] = u["agencyId"]
        u["agencyName"] = str(u.get("agencyName") or "").strip()
        u["agencyStakeholderId"] = normalize_id(u.get("agencyStakeholderId") or "")
        return u


    def resolve_campaign_identity_links(
        campaign: dict[str, Any],
        *,
        agencies: list[dict[str, Any]] | None = None,
        stakeholder_users: list[dict[str, Any]] | None = None,
        qr_logs: list[dict[str, Any]] | None = None,
        existing_registry: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """
        Build the canonical 3-module identity & QR link bundle for a campaign:
          Agency Permanent ID  <->  Campaign ID  <->  Stakeholder IDs (5 roles)  <->  QR Code
        """
        camp = dict(campaign or {})
        cid = normalize_id(camp.get("id") or camp.get("campaignId") or "")
        if not cid:
            cid = generate_campaign_id()
        jcode = canonical_job_code(cid, camp.get("jobCode") or "")

        # 1. Resolve Agency Permanent ID & Agency Stakeholder ID
        agency_list = [a for a in (agencies or []) if isinstance(a, dict)]
        raw_aid = normalize_id(
            camp.get("agencyId")
            or camp.get("agencyCode")
            or (camp.get("agencyDetails") or {}).get("agencyId")
            or (camp.get("agencyDetails") or {}).get("code")
            or ""
        )
        raw_aname = str(camp.get("agencyName") or (camp.get("agencyDetails") or {}).get("name") or "").strip()
        matched_agency: dict[str, Any] | None = None
        for a in agency_list:
            a_id = normalize_id(a.get("agencyId") or a.get("code") or (a.get("agency") or {}).get("code") or "")
            a_name = str(a.get("name") or a.get("label") or (a.get("agency") or {}).get("name") or "").strip()
            if raw_aid and a_id and a_id == raw_aid:
                matched_agency = a
                break
            if not raw_aid and raw_aname and a_name.lower() == raw_aname.lower():
                matched_agency = a
                break
        if not matched_agency and agency_list and (not raw_aid or raw_aid == "AGY-4827-1936"):
            matched_agency = agency_list[-1]

        agency_id = raw_aid
        agency_name = raw_aname
        agency_stk_id = normalize_id(
            camp.get("agencyStakeholderId")
            or (camp.get("agencyDetails") or {}).get("agencyStakeholderId")
            or ""
        )
        if matched_agency:
            ap = matched_agency.get("agency") if isinstance(matched_agency.get("agency"), dict) else {}
            agency_id = normalize_id(matched_agency.get("agencyId") or matched_agency.get("code") or ap.get("code") or agency_id)
            agency_name = str(matched_agency.get("name") or matched_agency.get("label") or ap.get("name") or agency_name).strip()
            agency_stk_id = normalize_id(
                matched_agency.get("agencyStakeholderId")
                or matched_agency.get("stakeholderId")
                or ap.get("agencyStakeholderId")
                or agency_stk_id
            )

        if not agency_id:
            agency_id = "AGY-4827-1936"
        if not agency_name:
            agency_name = "Kraft Media Solutions"
        if not agency_stk_id:
            # Deterministic fallback derived from agency_id so it stays stable
            digits = re.sub(r"[^0-9]", "", agency_id)
            suffix = (digits[-5:] if len(digits) >= 5 else digits.ljust(5, "0")) or "10001"
            agency_stk_id = f"STK-AGY-{suffix}"

        # 2. Resolve Stakeholder IDs per role (prefer stakeholders linked to this agency_id)
        users = [u for u in (stakeholder_users or []) if isinstance(u, dict)]
        existing_links = camp.get("stakeholderLinks") if isinstance(camp.get("stakeholderLinks"), dict) else {}
        reg_camp = {}
        if isinstance(existing_registry, dict) and isinstance(existing_registry.get("campaigns"), dict):
            reg_camp = existing_registry["campaigns"].get(cid) or {}
        reg_links = reg_camp.get("stakeholderLinks") if isinstance(reg_camp.get("stakeholderLinks"), dict) else {}

        stakeholder_links: dict[str, dict[str, Any]] = {}
        for role in ROLE_ORDER:
            prior = existing_links.get(role) if isinstance(existing_links.get(role), dict) else {}
            if not prior and isinstance(reg_links.get(role), dict):
                prior = reg_links.get(role) or {}

            role_users = [u for u in users if canonical_role(u.get("role")) == role]
            # Prefer explicit stakeholderId on campaign -> agency-matched user -> latest registered user
            chosen_user = None
            prior_sid = normalize_id(prior.get("stakeholderId") or "")
            if prior_sid:
                for u in role_users:
                    if normalize_id(u.get("stakeholderId")) == prior_sid:
                        chosen_user = u
                        break
            if not chosen_user and agency_id:
                for u in reversed(role_users):
                    if normalize_id(u.get("agencyId") or u.get("agencyCode") or "") == agency_id:
                        chosen_user = u
                        break
            if not chosen_user and role_users:
                chosen_user = role_users[-1]

            if chosen_user:
                sid = normalize_id(chosen_user.get("stakeholderId") or chosen_user.get("nizamId") or "")
                u_aid = normalize_id(chosen_user.get("agencyId") or chosen_user.get("agencyCode") or "")
                agency_matched = bool(agency_id and (not u_aid or u_aid == agency_id))
                stakeholder_links[role] = {
                    "role": role,
                    "label": ROLE_LABELS.get(role, role.title()),
                    "stakeholderId": sid,
                    "nizamId": str(chosen_user.get("nizamId") or sid),
                    "businessName": str(chosen_user.get("businessName") or chosen_user.get("label") or ROLE_LABELS.get(role, role)).strip(),
                    "email": str(chosen_user.get("email") or "").strip().lower(),
                    "agencyId": u_aid or agency_id,
                    "campaignId": cid,
                    "registered": True,
                    "agencyMatched": agency_matched,
                }
            elif prior_sid:
                stakeholder_links[role] = {
                    "role": role,
                    "label": ROLE_LABELS.get(role, role.title()),
                    "stakeholderId": prior_sid,
                    "nizamId": str(prior.get("nizamId") or prior_sid),
                    "businessName": str(prior.get("businessName") or ROLE_LABELS.get(role, role)).strip(),
                    "email": str(prior.get("email") or "").strip().lower(),
                    "agencyId": normalize_id(prior.get("agencyId") or agency_id),
                    "campaignId": cid,
                    "registered": bool(prior.get("registered", True)),
                    "agencyMatched": normalize_id(prior.get("agencyId") or agency_id) == agency_id,
                }
            else:
                stakeholder_links[role] = {
                    "role": role,
                    "label": ROLE_LABELS.get(role, role.title()),
                    "stakeholderId": "",
                    "nizamId": "",
                    "businessName": "",
                    "email": "",
                    "agencyId": agency_id,
                    "campaignId": cid,
                    "registered": False,
                    "agencyMatched": False,
                }

        # 3. Resolve QR Binding & Match with QR Activation Logs
        existing_qr = camp.get("qrBinding") if isinstance(camp.get("qrBinding"), dict) else {}
        if not existing_qr and isinstance(reg_camp.get("qrBinding"), dict):
            existing_qr = reg_camp.get("qrBinding") or {}

        device_id = normalize_id(
            existing_qr.get("deviceId")
            or existing_qr.get("device_id")
            or camp.get("qrDeviceId")
            or DEFAULT_QR_DEVICE_ID
        ) or DEFAULT_QR_DEVICE_ID
        qr_id = normalize_id(existing_qr.get("qrId") or "") or generate_qr_id(cid, device_id)
        pr_stk_id = stakeholder_links["proof-runner"].get("stakeholderId") or ""
        primary_stk_id = pr_stk_id or next(
            (stakeholder_links[r]["stakeholderId"] for r in ROLE_ORDER if stakeholder_links[r].get("stakeholderId")),
            agency_stk_id,
        )

        qr_payload = build_qr_payload(
            agency_id=agency_id,
            campaign_id=cid,
            stakeholder_id=pr_stk_id or primary_stk_id,
            agency_stakeholder_id=agency_stk_id,
            device_id=device_id,
            qr_id=qr_id,
        )

        # Find matching QR activation logs for this campaign
        camp_qr_logs: list[dict[str, Any]] = []
        for entry in (qr_logs or []):
            if not isinstance(entry, dict):
                continue
            ecid = normalize_id(entry.get("campaignId") or "")
            ejob = normalize_id(entry.get("jobCode") or "")
            if (ecid and ecid == cid) or (ejob and ejob == jcode):
                camp_qr_logs.append(entry)

        latest_qr = camp_qr_logs[0] if camp_qr_logs else None
        qr_verified = bool(existing_qr.get("verified"))
        qr_status = str(existing_qr.get("status") or "LINKED")
        last_scan_at = str(existing_qr.get("lastScanAt") or "")
        captured_url = str(existing_qr.get("capturedImageUrl") or "")
        scanned_by_stk = normalize_id(existing_qr.get("verifiedStakeholderId") or pr_stk_id)
        last_request_id = str(existing_qr.get("lastRequestId") or "")
        if latest_qr:
            qr_status = str(latest_qr.get("status") or qr_status)
            last_scan_at = str(latest_qr.get("timestamp") or latest_qr.get("createdAt") or last_scan_at)
            last_request_id = str(latest_qr.get("request_id") or last_request_id)
            if latest_qr.get("capturedImageUrl"):
                captured_url = str(latest_qr.get("capturedImageUrl"))
            if latest_qr.get("stakeholderId"):
                scanned_by_stk = normalize_id(latest_qr.get("stakeholderId"))
            if latest_qr.get("success") or str(latest_qr.get("status") or "").upper() in ("SUCCESS", "PROCESSING", "TRIGGERED"):
                qr_verified = True

        linked_count = sum(1 for r in ROLE_ORDER if stakeholder_links[r].get("stakeholderId"))
        agency_matched_count = sum(1 for r in ROLE_ORDER if stakeholder_links[r].get("agencyMatched"))

        if agency_id and cid and linked_count > 0 and qr_verified:
            match_status = "VERIFIED_MATCH"
        elif agency_id and cid and linked_count > 0:
            match_status = "LINKED"
        elif agency_id and cid:
            match_status = "AGENCY_CAMPAIGN_LINKED"
        else:
            match_status = "PENDING"

        qr_binding = {
            "qrId": qr_id,
            "deviceId": device_id,
            "hardwareQrUrl": DEFAULT_QR_URL_ALIAS,
            "qrCode": str(existing_qr.get("qrCode") or (latest_qr.get("qr_code") if latest_qr else "") or DEFAULT_QR_URL_ALIAS),
            "qrPayload": qr_payload,
            "agencyId": agency_id,
            "agencyName": agency_name,
            "agencyStakeholderId": agency_stk_id,
            "campaignId": cid,
            "jobCode": jcode,
            "stakeholderId": pr_stk_id or primary_stk_id,
            "proofRunnerStakeholderId": pr_stk_id,
            "verifiedStakeholderId": scanned_by_stk,
            "verified": qr_verified,
            "status": qr_status,
            "matchStatus": match_status,
            "lastRequestId": last_request_id,
            "lastScanAt": last_scan_at,
            "capturedImageUrl": captured_url,
            "scanCount": len(camp_qr_logs),
            "updatedAt": utc_now_iso(),
        }

        stakeholder_ids_list = [
            stakeholder_links[r]["stakeholderId"]
            for r in ROLE_ORDER
            if stakeholder_links[r].get("stakeholderId")
        ]

        return {
            "campaignId": cid,
            "jobCode": jcode,
            "agencyId": agency_id,
            "agencyCode": agency_id,
            "agencyName": agency_name,
            "agencyStakeholderId": agency_stk_id,
            "stakeholderLinks": stakeholder_links,
            "stakeholderIds": stakeholder_ids_list,
            "linkedStakeholderCount": linked_count,
            "agencyMatchedStakeholderCount": agency_matched_count,
            "qrBinding": qr_binding,
            "identityMatch": {
                "status": match_status,
                "agencyLinked": bool(agency_id),
                "campaignLinked": bool(cid),
                "stakeholdersLinked": linked_count,
                "totalRoles": len(ROLE_ORDER),
                "qrLinked": True,
                "qrVerified": qr_verified,
                "threeModuleLinked": bool(agency_id and cid and linked_count > 0),
            },
        }


    def verify_qr_identity_match(
        *,
        campaign: dict[str, Any] | None,
        scanned_qr: str,
        device_id: str,
        agency_id: str = "",
        campaign_id: str = "",
        stakeholder_id: str = "",
        stakeholder_role: str = "proof-runner",
        stakeholder_users: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """
        Verify that a QR scan matches Agency ID + Campaign ID + Stakeholder ID + QR Device.
        Returns a detailed verification summary persisted across all modules.
        """
        parsed = parse_qr_payload(scanned_qr)
        req_cid = normalize_id(campaign_id or parsed.get("campaignId") or (campaign or {}).get("id") or "")
        req_aid = normalize_id(agency_id or parsed.get("agencyId") or "")
        req_sid = normalize_id(stakeholder_id or parsed.get("stakeholderId") or "")
        req_dev = normalize_id(device_id or parsed.get("deviceId") or DEFAULT_QR_DEVICE_ID) or DEFAULT_QR_DEVICE_ID

        camp_cid = normalize_id((campaign or {}).get("id") or (campaign or {}).get("campaignId") or "")
        camp_aid = normalize_id((campaign or {}).get("agencyId") or (campaign or {}).get("agencyCode") or "")
        camp_aname = str((campaign or {}).get("agencyName") or "").strip()
        camp_astk = normalize_id((campaign or {}).get("agencyStakeholderId") or "")
        camp_qr = (campaign or {}).get("qrBinding") if isinstance((campaign or {}).get("qrBinding"), dict) else {}
        expected_dev = normalize_id(camp_qr.get("deviceId") or DEFAULT_QR_DEVICE_ID) or DEFAULT_QR_DEVICE_ID
        expected_qr_id = normalize_id(camp_qr.get("qrId") or "") or (generate_qr_id(camp_cid or req_cid, expected_dev) if (camp_cid or req_cid) else "")

        # Lookup registered stakeholder user
        matched_user = None
        for u in (stakeholder_users or []):
            if not isinstance(u, dict):
                continue
            if req_sid and normalize_id(u.get("stakeholderId") or u.get("nizamId") or "") == req_sid:
                matched_user = u
                break

        user_aid = normalize_id((matched_user or {}).get("agencyId") or (matched_user or {}).get("agencyCode") or "")
        effective_aid = req_aid or user_aid or camp_aid

        campaign_matched = bool(camp_cid and req_cid and camp_cid == req_cid)
        if parsed.get("campaignId") and camp_cid and parsed["campaignId"] != camp_cid:
            campaign_matched = False

        agency_matched = bool(camp_aid and effective_aid and camp_aid == effective_aid)
        if parsed.get("agencyId") and camp_aid and parsed["agencyId"] != camp_aid:
            agency_matched = False

        # Check stakeholder link against campaign + registered user
        camp_links = (campaign or {}).get("stakeholderLinks") if isinstance((campaign or {}).get("stakeholderLinks"), dict) else {}
        role_link = camp_links.get(canonical_role(stakeholder_role)) if isinstance(camp_links.get(canonical_role(stakeholder_role)), dict) else {}
        expected_sid = normalize_id(role_link.get("stakeholderId") or camp_qr.get("proofRunnerStakeholderId") or "")

        stakeholder_matched = False
        if req_sid:
            if not expected_sid or expected_sid == req_sid:
                stakeholder_matched = True
            if parsed.get("stakeholderId") and parsed["stakeholderId"] != req_sid:
                stakeholder_matched = False

        qr_matched = bool(req_dev and (req_dev == expected_dev or expected_dev == DEFAULT_QR_DEVICE_ID))
        if parsed.get("qrId") and expected_qr_id and parsed["qrId"] != expected_qr_id:
            qr_matched = False

        all_matched = bool(campaign_matched and agency_matched and stakeholder_matched and qr_matched)
        mismatches: list[str] = []
        if not campaign_matched:
            mismatches.append(f"Campaign mismatch (expected {camp_cid or 'unknown'}, got {req_cid or 'none'})")
        if not agency_matched:
            mismatches.append(f"Agency mismatch (expected {camp_aid or 'unknown'}, got {effective_aid or 'none'})")
        if not stakeholder_matched:
            mismatches.append(f"Stakeholder mismatch (expected {expected_sid or 'registered STK ID'}, got {req_sid or 'none'})")
        if not qr_matched:
            mismatches.append(f"QR Device mismatch (expected {expected_dev}, got {req_dev})")

        status = "MATCHED" if all_matched else ("PARTIAL" if (campaign_matched and qr_matched) else "MISMATCH")
        return {
            "matched": all_matched,
            "status": status,
            "agencyId": camp_aid or effective_aid,
            "agencyName": camp_aname,
            "agencyStakeholderId": camp_astk,
            "campaignId": camp_cid or req_cid,
            "jobCode": canonical_job_code(camp_cid or req_cid),
            "stakeholderId": req_sid or expected_sid,
            "expectedStakeholderId": expected_sid,
            "qrId": expected_qr_id,
            "deviceId": req_dev,
            "expectedDeviceId": expected_dev,
            "checks": {
                "agencyMatched": agency_matched,
                "campaignMatched": campaign_matched,
                "stakeholderMatched": stakeholder_matched,
                "qrMatched": qr_matched,
            },
            "mismatches": mismatches,
            "parsedQr": parsed,
            "verifiedAt": utc_now_iso(),
        }


    def rebuild_identity_registry(
        *,
        agency_accounts: list[dict[str, Any]] | None = None,
        workspace_agencies: list[dict[str, Any]] | None = None,
        stakeholder_users: list[dict[str, Any]] | None = None,
        campaigns: list[dict[str, Any]] | None = None,
        qr_logs: list[dict[str, Any]] | None = None,
        existing_registry: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Build a complete, consistent identity_registry.json document across all 4 modules."""
        reg = empty_identity_registry()
        if isinstance(existing_registry, dict):
            reg["version"] = int(existing_registry.get("version") or 1) + 1

        # Combine agency accounts + workspace agencies
        combined_agencies: list[dict[str, Any]] = []
        seen_aids: set[str] = set()
        existing_stk_ids: set[str] = set()
        for a in (agency_accounts or []):
            if not isinstance(a, dict):
                continue
            fixed = ensure_agency_record_ids(a, seen_aids, existing_stk_ids)
            combined_agencies.append(fixed)
            aid = fixed["agencyId"]
            ap = fixed.get("agency") or {}
            reg["agencies"][aid] = {
                "agencyId": aid,
                "agencyStakeholderId": fixed["agencyStakeholderId"],
                "name": str(ap.get("name") or fixed.get("label") or "").strip(),
                "business": str(ap.get("business") or "OOH Media Agency").strip(),
                "email": str(fixed.get("email") or ap.get("email") or "").strip().lower(),
                "mobile": str(ap.get("mobile") or "").strip(),
                "gst": str(ap.get("gst") or "").strip(),
                "address": str(ap.get("address") or "").strip(),
                "createdAt": fixed.get("createdAt") or utc_now_iso(),
            }
        for a in (workspace_agencies or []):
            if not isinstance(a, dict):
                continue
            aid = normalize_id(a.get("agencyId") or a.get("nizamId") or a.get("code") or "")
            if aid and aid not in reg["agencies"]:
                astk = normalize_id(a.get("agencyStakeholderId") or a.get("stakeholderId") or "")
                if not astk or not astk.startswith("STK-"):
                    astk = generate_stakeholder_id("agency", existing_stk_ids)
                existing_stk_ids.add(astk)
                entry = {
                    "agencyId": aid,
                    "agencyStakeholderId": astk,
                    "name": str(a.get("name") or "").strip(),
                    "business": str(a.get("business") or "OOH Media Agency").strip(),
                    "email": str(a.get("email") or "").strip().lower(),
                    "mobile": str(a.get("mobile") or a.get("phone") or "").strip(),
                    "gst": str(a.get("gst") or "").strip(),
                    "address": str(a.get("address") or a.get("city") or "").strip(),
                    "createdAt": a.get("createdAt") or utc_now_iso(),
                }
                reg["agencies"][aid] = entry
                combined_agencies.append(entry)

        # Normalize stakeholder users
        normalized_users: list[dict[str, Any]] = []
        for u in (stakeholder_users or []):
            if not isinstance(u, dict):
                continue
            nu = ensure_stakeholder_user_ids(u, existing_stk_ids)
            normalized_users.append(nu)
            sid = nu["stakeholderId"]
            reg["stakeholders"][sid] = {
                "stakeholderId": sid,
                "nizamId": nu.get("nizamId") or sid,
                "role": nu["role"],
                "label": ROLE_LABELS.get(nu["role"], nu["role"].title()),
                "businessName": str(nu.get("businessName") or nu.get("label") or "").strip(),
                "email": str(nu.get("email") or "").strip().lower(),
                "mobile": str(nu.get("mobile") or "").strip(),
                "agencyId": nu.get("agencyId") or "",
                "agencyName": nu.get("agencyName") or (reg["agencies"].get(nu.get("agencyId") or "", {}).get("name") or ""),
                "agencyStakeholderId": nu.get("agencyStakeholderId") or (reg["agencies"].get(nu.get("agencyId") or "", {}).get("agencyStakeholderId") or ""),
                "campaignIds": [],
                "createdAt": nu.get("createdAt") or utc_now_iso(),
            }

        # Resolve campaign links & QR bindings
        for c in (campaigns or []):
            if not isinstance(c, dict):
                continue
            cid = normalize_id(c.get("id") or c.get("campaignId") or "")
            if not cid:
                continue
            links = resolve_campaign_identity_links(
                c,
                agencies=combined_agencies,
                stakeholder_users=normalized_users,
                qr_logs=qr_logs,
                existing_registry=existing_registry,
            )
            reg["campaigns"][cid] = {
                **links,
                "name": str(c.get("name") or cid).strip(),
                "brand": str(c.get("brand") or "").strip(),
                "status": str(c.get("status") or "").strip(),
                "updatedAt": c.get("updatedAt") or utc_now_iso(),
            }
            qr_b = links["qrBinding"]
            reg["qrBindings"][qr_b["qrId"]] = qr_b
            reg["qrBindings"][cid] = qr_b
            for role_info in links["stakeholderLinks"].values():
                sid = role_info.get("stakeholderId")
                if sid and sid in reg["stakeholders"] and cid not in reg["stakeholders"][sid]["campaignIds"]:
                    reg["stakeholders"][sid]["campaignIds"].append(cid)

        reg["updatedAt"] = utc_now_iso()
        return reg
    _mod = _types.ModuleType("taaraa_identity")
    _mod.__file__ = __file__
    for _k, _v in locals().items():
        if _k not in ("_types", "_mod", "_k", "_v"):
            setattr(_mod, _k, _v)
    sys.modules["taaraa_identity"] = _mod
    return _mod

_tid = _build_embedded_taaraa_identity()

_IS_SERVERLESS = bool(os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"))
_SERVERLESS_TMP_ROOT = os.path.join(os.environ.get("TMPDIR") or "/tmp", "taaraa_stakeholders")

ASSETS_DIR = os.path.join(BASE_DIR, "assets")
STATIC_DIR = os.path.join(BASE_DIR, "static")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")
MEDIA_DIR = os.path.join(_SERVERLESS_TMP_ROOT, "uploads") if _IS_SERVERLESS else os.path.join(STATIC_DIR, "uploads")
SHARED_AGENCY_DIR = os.path.normpath(os.path.join(BASE_DIR, "..", "Agency Brand"))
SHARED_AGENCY_ENV = os.path.join(SHARED_AGENCY_DIR, ".env")
if _IS_SERVERLESS:
    LOCAL_DATA_DIR = os.path.join(_SERVERLESS_TMP_ROOT, "data")
elif os.path.isdir(SHARED_AGENCY_DIR):
    LOCAL_DATA_DIR = os.path.join(SHARED_AGENCY_DIR, "data")
else:
    LOCAL_DATA_DIR = os.path.join(BASE_DIR, "data")
LOCAL_DOC_DIR = os.path.join(LOCAL_DATA_DIR, "local_documents")
LOCAL_PENDING_SYNC_FILE = os.path.join(LOCAL_DATA_DIR, "pending_sync.json")

# ===========================================================================
# Integrated Runtime Environment Configuration (merged directly from .env)
# ===========================================================================
_EMBEDDED_ENV_CONFIG: dict[str, str] = {
    "PORT": "5002",
    "MAIN_APP_URL": "http://127.0.0.1:5000",
    "BOARD_SITE_URL": "http://127.0.0.1:5001",
    "STAKEHOLDERS_APP_URL": "http://127.0.0.1:5002",
    "PROOF_RUNNER_URL": "http://127.0.0.1:5003",
    "BOARD_ID": "ST-BOARD-CH01",
    # --- Supabase (synced with Agency Brand/.env locally & Vercel Env Vars in production) ---
    "SUPABASE_URL": "https://merscfrtbbufafegohcl.supabase.co",
    "SUPABASE_PUBLISHABLE_KEY": "sb_publishable_adieypxkANto0yfIfH1rkA_hYSmmhLe",
    "SUPABASE_JWKS_URL": "https://merscfrtbbufafegohcl.supabase.co/auth/v1/.well-known/jwks.json",
    "SUPABASE_BUCKET": "TaaraOS",
    "SUPABASE_PUBLIC_BASE": "https://merscfrtbbufafegohcl.supabase.co/storage/v1/object/public/TaaraOS",
    # JSON data lives in Postgres table app_documents (auto = use table when it exists, else bucket)
    "SUPABASE_STORAGE_MODE": "auto",
    "SUPABASE_DB_TABLE": "app_documents",
    # 1 = also keep JSON copies in the bucket (interconnects all bucket-backed sites)
    "SUPABASE_MIRROR_TO_BUCKET": "1",
    "SUPABASE_CACHE_TTL": "2",
    # --- External Image Request / Sender Module Webhook ---
    "IMAGE_REQUEST_API_KEY": "taaraa_img_req_9f4c2b8e7a1d6053c8b2e4f1a9d7c305",
    "IMAGE_SENDER_WEBHOOK_URL": "http://127.0.0.1:5001/api/image-requests/webhook",
    # --- QR-based Billboard Image Capture Activation API (Proof Runner) ---
    "QR_ACTIVATION_API_URL": "https://64.227.163.57/api/qr-activation",
    "QR_ACTIVATION_API_KEY": "bb_qr_x15fernLXWtVfVGfshF7mSQom2KZ3m2IALEjQ6__FbY",
    "QR_ACTIVATION_HEALTH_URL": "https://64.227.163.57/health",
    "QR_ACTIVATION_DOCS_URL": "https://64.227.163.57/docs",
    "QR_ACTIVATION_TIMEOUT": "20",
}

# Load Agency Brand/.env FIRST when present as single unified DB & shared key source
# (never overriding PORT), then apply embedded Stakeholders defaults (no local .env required).
_tid.load_unified_env(os.path.join(BASE_DIR, ".env"), default_port=int(_EMBEDDED_ENV_CONFIG["PORT"]))
for _ek, _ev in _EMBEDDED_ENV_CONFIG.items():
    if not os.environ.get(_ek):
        os.environ[_ek] = _ev

app = Flask(__name__, template_folder=TEMPLATES_DIR, static_folder=STATIC_DIR)
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)
app.secret_key = (
    os.environ.get("FLASK_SECRET_KEY")
    or os.environ.get("SECRET_KEY")
    or hashlib.sha256(f"taaraa-diy-session-{BASE_DIR}".encode("utf-8")).hexdigest()
)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = _IS_SERVERLESS
if isinstance(app.json, DefaultJSONProvider):
    app.json.ensure_ascii = False
CORS(app)


@app.after_request
def _no_store_api_responses(resp):
    if request.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        resp.headers["Pragma"] = "no-cache"
    return resp


PORT = int(os.environ.get("PORT") or _EMBEDDED_ENV_CONFIG["PORT"])
MAIN_APP_URL = (os.environ.get("MAIN_APP_URL") or _EMBEDDED_ENV_CONFIG["MAIN_APP_URL"]).strip().rstrip("/") or _EMBEDDED_ENV_CONFIG["MAIN_APP_URL"]
BOARD_SITE_URL = (os.environ.get("BOARD_SITE_URL") or _EMBEDDED_ENV_CONFIG["BOARD_SITE_URL"]).strip().rstrip("/") or _EMBEDDED_ENV_CONFIG["BOARD_SITE_URL"]
STAKEHOLDERS_APP_URL = (os.environ.get("STAKEHOLDERS_APP_URL") or _EMBEDDED_ENV_CONFIG["STAKEHOLDERS_APP_URL"]).strip().rstrip("/") or _EMBEDDED_ENV_CONFIG["STAKEHOLDERS_APP_URL"]
PROOF_RUNNER_URL = (os.environ.get("PROOF_RUNNER_URL") or _EMBEDDED_ENV_CONFIG["PROOF_RUNNER_URL"]).strip().rstrip("/") or _EMBEDDED_ENV_CONFIG["PROOF_RUNNER_URL"]
BOARD_ID = (os.environ.get("BOARD_ID") or _EMBEDDED_ENV_CONFIG["BOARD_ID"]).strip()

# Secret keys MUST come from environment variables (Vercel Project Settings or local Agency Brand/.env)
# — never hardcode secrets in tracked source files or GitHub Secret Scanning will auto-revoke them.
OPENAI_API_KEY = (os.environ.get("OPENAI_API_KEY") or "").strip()

# --- External Image Request / Sender Module Webhook ---
IMAGE_REQUEST_API_KEY = (
    os.environ.get("IMAGE_REQUEST_API_KEY")
    or _EMBEDDED_ENV_CONFIG["IMAGE_REQUEST_API_KEY"]
).strip()
IMAGE_SENDER_WEBHOOK_URL = (
    os.environ.get("IMAGE_SENDER_WEBHOOK_URL")
    or _EMBEDDED_ENV_CONFIG["IMAGE_SENDER_WEBHOOK_URL"]
).strip()

# --- QR-based Billboard Image Capture Activation API (Proof Runner) ---
QR_ACTIVATION_API_URL = (os.environ.get("QR_ACTIVATION_API_URL") or _EMBEDDED_ENV_CONFIG["QR_ACTIVATION_API_URL"]).strip()
QR_ACTIVATION_API_KEY = (os.environ.get("QR_ACTIVATION_API_KEY") or _EMBEDDED_ENV_CONFIG["QR_ACTIVATION_API_KEY"]).strip()
QR_ACTIVATION_HEALTH_URL = (os.environ.get("QR_ACTIVATION_HEALTH_URL") or _EMBEDDED_ENV_CONFIG["QR_ACTIVATION_HEALTH_URL"]).strip()
QR_ACTIVATION_DOCS_URL = (os.environ.get("QR_ACTIVATION_DOCS_URL") or _EMBEDDED_ENV_CONFIG["QR_ACTIVATION_DOCS_URL"]).strip()
QR_ACTIVATION_TIMEOUT = max(5, int(os.environ.get("QR_ACTIVATION_TIMEOUT") or _EMBEDDED_ENV_CONFIG["QR_ACTIVATION_TIMEOUT"] or 20))
QR_ACTIVATION_CONFIG_PATH = "json_db/qr_activation_config.json"
QR_ACTIVATION_LOGS_PATH = "json_db/qr_activation_logs.json"
_QR_ACT_LOCK = threading.RLock()
_QR_USED_REQUEST_IDS: set[str] = set()
_QR_LAST_SCAN_BY_DEVICE: dict[str, tuple[str, float, dict[str, Any]]] = {}
_QR_REQ_SEQ = 0
_IST_TZ = timezone(timedelta(hours=5, minutes=30))


# ===========================================================================
# Supabase Database (Postgres app_documents + Storage Bucket) Credentials
# ===========================================================================

SUPABASE_URL = (
    os.environ.get("SUPABASE_URL")
    or _EMBEDDED_ENV_CONFIG["SUPABASE_URL"]
).strip().rstrip("/")
SUPABASE_PUBLISHABLE_KEY = (
    os.environ.get("SUPABASE_PUBLISHABLE_KEY")
    or _EMBEDDED_ENV_CONFIG["SUPABASE_PUBLISHABLE_KEY"]
).strip()
SUPABASE_SECRET_KEY = (
    os.environ.get("SUPABASE_SECRET_KEY")
    or os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
    or ""
).strip()
SUPABASE_JWKS_URL = (
    os.environ.get("SUPABASE_JWKS_URL")
    or _EMBEDDED_ENV_CONFIG["SUPABASE_JWKS_URL"]
).strip()
SUPABASE_BUCKET = (os.environ.get("SUPABASE_BUCKET") or _EMBEDDED_ENV_CONFIG["SUPABASE_BUCKET"]).strip() or _EMBEDDED_ENV_CONFIG["SUPABASE_BUCKET"]
SUPABASE_PUBLIC_BASE = (
    os.environ.get("SUPABASE_PUBLIC_BASE")
    or f"{SUPABASE_URL}/storage/v1/object/public/{SUPABASE_BUCKET}"
).strip().rstrip("/")

# JSON data lives in Postgres table app_documents (auto = use table when it exists, else bucket)
SUPABASE_STORAGE_MODE = (os.environ.get("SUPABASE_STORAGE_MODE") or _EMBEDDED_ENV_CONFIG["SUPABASE_STORAGE_MODE"]).strip().lower() or "auto"
SUPABASE_DB_TABLE = (os.environ.get("SUPABASE_DB_TABLE") or _EMBEDDED_ENV_CONFIG["SUPABASE_DB_TABLE"]).strip() or "app_documents"
SUPABASE_MIRROR_TO_BUCKET = str(os.environ.get("SUPABASE_MIRROR_TO_BUCKET", _EMBEDDED_ENV_CONFIG["SUPABASE_MIRROR_TO_BUCKET"])).strip().lower() in ("1", "true", "yes", "on")
SUPABASE_CACHE_TTL = float(os.environ.get("SUPABASE_CACHE_TTL") or _EMBEDDED_ENV_CONFIG["SUPABASE_CACHE_TTL"])

VALID_ROLES = ("printer", "fabricator", "logistics", "installer", "proof-runner")
BOARD_PROCESS_SEQUENCE: tuple[dict[str, Any], ...] = (
    {"step": 1, "role": "fabricator", "label": "Fabricator", "processLabel": "Process 1"},
    {"step": 2, "role": "printer", "label": "Printer", "processLabel": "Process 2"},
    {"step": 3, "role": "logistics", "label": "Logistics", "processLabel": "Process 3"},
    {"step": 4, "role": "installer", "label": "Installer", "processLabel": "Process 4"},
    {"step": 5, "role": "proof-runner", "label": "Proof Runner", "processLabel": "Process 5"},
)
_STATUS_WEIGHT = {
    "completed": 3,
    "dispatched": 2,
    "uploaded": 2,
    "pending": 1,
    "locked": 0,
}

def _build_pooled_session() -> requests.Session:
    s = requests.Session()
    adapter = HTTPAdapter(pool_connections=8, pool_maxsize=32, max_retries=1)
    s.mount("https://", adapter)
    s.mount("http://", adapter)
    return s


_SESSION = _build_pooled_session()


def _get_session() -> requests.Session:
    # One process-wide pooled session. The previous thread-local session was
    # recreated for every short-lived ThreadPoolExecutor worker, which forced a
    # brand-new TLS handshake to Supabase on almost every read.
    return _SESSION


def _json_clone(obj: Any) -> Any:
    """Fast deep copy for JSON-shaped data (dict/list/scalars); ~5x faster than copy.deepcopy."""
    if isinstance(obj, dict):
        return {k: _json_clone(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_json_clone(v) for v in obj]
    return obj


def _safe_int(val: Any, default: int, min_val: int | None = None, max_val: int | None = None) -> int:
    try:
        num = int(val)
    except (TypeError, ValueError):
        return default
    if min_val is not None and num < min_val:
        return min_val
    if max_val is not None and num > max_val:
        return max_val
    return num


def _safe_float(val: Any, default: float = 0.0) -> float:
    if val in (None, ""):
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _safe_optional_float(val: Any) -> float | None:
    if val in (None, ""):
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _as_dict(val: Any, default: dict[str, Any] | None = None) -> dict[str, Any]:
    if isinstance(val, dict):
        return val
    return dict(default) if default is not None else {}


_LOCK = threading.RLock()
_CACHE_LOCK = threading.RLock()
_JSON_CACHE: dict[str, tuple[float, str, Any]] = {}
_IMG_LIST_CACHE: dict[str, Any] = {"ts": 0.0, "data": None, "refreshing": False}
_JSON_TTL = max(0.5, _safe_float(SUPABASE_CACHE_TTL, 2.0))
_IMG_TTL = 12.0
_SYNC_LOCK = threading.RLock()
_SYNC_VERSION = 1
_LAST_SYNC_META: dict[str, Any] = {"version": 1, "reason": "init", "ts": ""}
_SSE_SUBSCRIBERS: set[queue.Queue] = set()
_WATCHER_STARTED = False
_HOT_WATCH_PATHS = (
    "records/workspace.json",
    "json_db/campaigns.json",
    "records/stakeholder_dispatches.json",
    "json_db/board_workflow.json",
    "records/app_state.json",
    "json_db/board_signals.json",
    "json_db/brand_creatives.json",
    "records/ibox_feeds.json",
)
_TABLE_STATE: dict[str, Any] = {"available": None, "checkedAt": 0.0}
_SUPABASE_AUTH_STATE: dict[str, Any] = {
    "mode": "unknown",
    "canWrite": False,
    "secretKeyValid": False,
    "warning": None,
}


def _get_sync_version() -> int:
    with _SYNC_LOCK:
        return _SYNC_VERSION


def _bump_sync_version(reason: str = "update", meta: dict | None = None) -> int:
    global _SYNC_VERSION
    now_iso = datetime.now(timezone.utc).isoformat()
    with _SYNC_LOCK:
        _SYNC_VERSION += 1
        ver = _SYNC_VERSION
        payload = {"version": ver, "reason": reason, "ts": now_iso, **(meta or {})}
        _LAST_SYNC_META.clear()
        _LAST_SYNC_META.update(payload)
        dead = []
        for q in list(_SSE_SUBSCRIBERS):
            try:
                q.put_nowait(payload)
            except Exception:
                dead.append(q)
        for q in dead:
            _SSE_SUBSCRIBERS.discard(q)
        return ver


def invalidate_supabase_cache(paths: list[str] | None = None, reason: str = "invalidate") -> int:
    with _CACHE_LOCK:
        if paths:
            for p in paths:
                clean = (p or "").lstrip("/")
                _JSON_CACHE.pop(clean, None)
        else:
            _JSON_CACHE.clear()
            _IMG_LIST_CACHE["ts"] = 0.0
    return _bump_sync_version(reason, {"invalidated": paths or "all"})


def _collect_peer_base_urls(*, include_board: bool = True, include_main: bool = True, include_pr: bool = True) -> list[str]:
    candidates: list[str] = []
    if include_board:
        candidates.append(BOARD_SITE_URL)
        if not _IS_SERVERLESS:
            candidates.append("http://127.0.0.1:5001")
    if include_main:
        candidates.append(MAIN_APP_URL)
        if not _IS_SERVERLESS:
            candidates.append("http://127.0.0.1:5000")
    if include_pr:
        candidates.append(PROOF_RUNNER_URL)
        if not _IS_SERVERLESS:
            candidates.append("http://127.0.0.1:5003")
    seen: set[str] = set()
    out: list[str] = []
    for raw in candidates:
        base = (raw or "").strip().rstrip("/")
        if not base:
            continue
        parsed = urlparse(base)
        host = (parsed.hostname or "").lower()
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        is_loopback = host in ("127.0.0.1", "localhost", "::1")
        if _IS_SERVERLESS and is_loopback:
            continue
        if is_loopback and port == PORT:
            continue
        key = f"{parsed.scheme}://{('127.0.0.1' if host == 'localhost' else host)}:{port}"
        if key in seen:
            continue
        seen.add(key)
        out.append(base)
    return out


def _notify_peer_modules(paths: list[str] | None = None) -> None:
    """Ping peer TAARAA modules so their SSE streams wake up immediately."""
    peers = _collect_peer_base_urls(include_board=True, include_main=True, include_pr=True)
    if not peers:
        return
    clean_paths = [str(p).lstrip("/") for p in (paths or []) if p]
    body = {"paths": clean_paths, "source": "stakeholders"} if clean_paths else {"source": "stakeholders"}

    def _run():
        for base in peers:
            try:
                _get_session().post(f"{base}/api/db/invalidate", json=body, timeout=1.5)
            except Exception:
                pass

    if _IS_SERVERLESS:
        _run()
    else:
        threading.Thread(target=_run, daemon=True).start()


def _trigger_board_hub(payload: dict[str, Any]) -> None:
    """Push a real-time DIY process event directly into TAARAA TRIGGER (Boards Simulation 5001)."""
    if not isinstance(payload, dict) or not payload.get("campaignId") or not payload.get("role"):
        return
    board_urls = _collect_peer_base_urls(include_board=True, include_main=False, include_pr=False)
    if not board_urls:
        return
    data = dict(payload)

    def _run():
        for base in board_urls:
            try:
                resp = _get_session().post(
                    f"{base}/api/interconnect/diy-trigger",
                    json=data,
                    timeout=2.5,
                )
                if resp.ok:
                    return
            except Exception:
                continue

    if _IS_SERVERLESS:
        _run()
    else:
        threading.Thread(target=_run, daemon=True).start()


def _auth_headers(extra: dict | None = None) -> dict:
    return _tid.supabase_auth_headers(SUPABASE_SECRET_KEY, extra)


def _publishable_headers(extra: dict | None = None) -> dict:
    return _tid.supabase_auth_headers(SUPABASE_PUBLISHABLE_KEY, extra)


def _is_auth_rejection(resp) -> bool:
    if resp is None:
        return False
    if resp.status_code in (401, 403):
        return True
    if resp.status_code == 400:
        txt = (resp.text or "").lower()
        return (
            "unauthorized" in txt
            or "invalid compact jws" in txt
            or "accessdenied" in txt
            or "unregistered api key" in txt
            or "invalid jwt" in txt
        )
    return False


def _set_auth_state(mode: str, can_write: bool, secret_valid: bool, warning: str | None = None) -> None:
    _SUPABASE_AUTH_STATE["mode"] = mode
    _SUPABASE_AUTH_STATE["canWrite"] = bool(can_write)
    _SUPABASE_AUTH_STATE["secretKeyValid"] = bool(secret_valid)
    _SUPABASE_AUTH_STATE["warning"] = warning


def get_supabase_auth_state() -> dict:
    return dict(_SUPABASE_AUTH_STATE)


def ensure_bucket_exists() -> tuple[bool, dict, str | None]:
    """Create the public Supabase storage bucket if it does not exist yet."""
    try:
        resp = _get_session().post(
            f"{SUPABASE_URL}/storage/v1/bucket",
            json={"id": SUPABASE_BUCKET, "name": SUPABASE_BUCKET, "public": True},
            headers=_auth_headers({"Content-Type": "application/json"}),
            timeout=12,
        )
        if resp.ok or resp.status_code == 409 or "already exists" in (resp.text or "").lower():
            return True, (resp.json() if resp.content else {"id": SUPABASE_BUCKET, "public": True}), None
        return False, {}, f"Supabase bucket create HTTP {resp.status_code}: {resp.text[:200]}"
    except Exception as err:
        return False, {}, str(err)


def normalize_role(raw_role: Any) -> str:
    r = str(raw_role or "").strip().lower().replace("_", "-")
    return r if r in VALID_ROLES else ""


def is_supabase_url(url: str | None) -> bool:
    return bool(
        url
        and isinstance(url, str)
        and (
            f"{SUPABASE_URL}/storage/v1/object/public/" in url
            or ".supabase.co/storage/v1/object/public/" in url
        )
    )


def get_masked_summary() -> str:
    host = SUPABASE_URL.replace("https://", "").replace("http://", "")
    return f"supabase://{host}/storage/{SUPABASE_BUCKET}"


def _probe_supabase_key(api_key: str) -> tuple[bool, str | None]:
    """Verify whether a Supabase API key is registered for this project via /auth/v1/health."""
    if not api_key:
        return False, "Missing API key"
    try:
        r = _get_session().get(
            f"{SUPABASE_URL}/auth/v1/health",
            headers={"apikey": api_key},
            timeout=8,
        )
        if r.ok:
            return True, None
        return False, f"HTTP {r.status_code}: {r.text[:160]}"
    except Exception as err:
        return False, str(err)


def check_bucket_health() -> tuple[bool, dict, int, str | None]:
    start = time.time()
    try:
        sec_ok, sec_probe_err = _probe_supabase_key(SUPABASE_SECRET_KEY)
        if sec_ok:
            resp = _get_session().get(
                f"{SUPABASE_URL}/storage/v1/bucket/{quote(SUPABASE_BUCKET, safe='')}",
                headers=_auth_headers(),
                timeout=12,
            )
            latency_ms = int((time.time() - start) * 1000)
            if resp.ok:
                _set_auth_state("secret", True, True, None)
                return True, resp.json(), latency_ms, None
            if resp.status_code == 404 or (resp.status_code == 400 and "nosuchbucket" in (resp.text or "").lower()):
                created_ok, created_info, create_err = ensure_bucket_exists()
                if created_ok:
                    _set_auth_state("secret", True, True, None)
                    return True, created_info, int((time.time() - start) * 1000), None
                _set_auth_state("disconnected", False, False, create_err)
                return False, {}, int((time.time() - start) * 1000), create_err

        # Secret key unregistered/rejected — verify publishable key + public bucket access
        pub_ok, _pub_err = _probe_supabase_key(SUPABASE_PUBLISHABLE_KEY)
        secret_err = (
            f"SUPABASE_SECRET_KEY rejected by Supabase ({sec_probe_err or 'Unregistered API key'}). "
            "Live data is read-only until you put the current secret key from Supabase Dashboard -> "
            "Project Settings -> API Keys into .env as SUPABASE_SECRET_KEY and restart."
        )
        for probe_path in ("records/app_state.json", "records/workspace.json", "json_db/board_workflow.json"):
            pub_resp = _get_session().get(
                f"{SUPABASE_PUBLIC_BASE}/{quote(probe_path, safe='/')}",
                timeout=10,
            )
            if pub_resp.ok:
                _set_auth_state("publishable-readonly", False, False, secret_err)
                return True, {"id": SUPABASE_BUCKET, "public": True, "authMode": "publishable-readonly"}, int((time.time() - start) * 1000), secret_err

        if pub_ok:
            _set_auth_state("publishable-readonly", False, False, secret_err)
            return True, {"id": SUPABASE_BUCKET, "public": True, "authMode": "publishable-readonly"}, int((time.time() - start) * 1000), secret_err

        jwks_resp = _get_session().get(SUPABASE_JWKS_URL, timeout=8)
        if jwks_resp.ok:
            _set_auth_state("publishable-readonly", False, False, secret_err)
            return True, {"id": SUPABASE_BUCKET, "public": True, "authMode": "publishable-readonly"}, int((time.time() - start) * 1000), secret_err

        latency_ms = int((time.time() - start) * 1000)
        _set_auth_state("disconnected", False, False, secret_err)
        return False, {}, latency_ms, secret_err
    except Exception as err:
        latency_ms = int((time.time() - start) * 1000)
        _set_auth_state("disconnected", False, False, str(err))
        return False, {}, latency_ms, str(err)


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Supabase Postgres Table (app_documents) + Bucket Mirror JSON Operations
# ---------------------------------------------------------------------------

_AUTH_PROBE: dict[str, Any] = {"done": False, "secretValid": None, "checkedAt": 0.0}
_AUTH_PROBE_LOCK = threading.Lock()
_AUTH_REPROBE_SECONDS = 300.0


def _ensure_auth_probed() -> bool:
    """Probe SUPABASE_SECRET_KEY once (re-checked every 5 min) and return whether it is valid.

    When the key is rejected we switch straight to public read-only mode, so reads
    no longer pay for a failing secret-key request before the public fallback.
    """
    now = time.time()
    if _AUTH_PROBE["done"] and (now - float(_AUTH_PROBE["checkedAt"] or 0.0)) < _AUTH_REPROBE_SECONDS:
        return bool(_AUTH_PROBE["secretValid"])
    with _AUTH_PROBE_LOCK:
        if _AUTH_PROBE["done"] and (time.time() - float(_AUTH_PROBE["checkedAt"] or 0.0)) < _AUTH_REPROBE_SECONDS:
            return bool(_AUTH_PROBE["secretValid"])
        ok, err = _probe_supabase_key(SUPABASE_SECRET_KEY)
        if err and not ok and not str(err).startswith("HTTP"):
            # Network error, not a rejected key: don't flip modes, retry soon.
            _AUTH_PROBE.update({"done": True, "secretValid": _AUTH_PROBE.get("secretValid") or False, "checkedAt": time.time() - _AUTH_REPROBE_SECONDS + 15})
            return bool(_AUTH_PROBE["secretValid"])
        _AUTH_PROBE.update({"done": True, "secretValid": ok, "checkedAt": time.time()})
        if ok:
            if _SUPABASE_AUTH_STATE.get("mode") in ("unknown", "publishable-readonly", "disconnected"):
                _set_auth_state("secret", True, True, None)
        else:
            _set_auth_state(
                "publishable-readonly",
                False,
                False,
                f"SUPABASE_SECRET_KEY was rejected by Supabase ({err}). Live data is read from the public "
                "TaaraOS bucket but NOTHING can be saved. Put the current secret key from Supabase "
                "Dashboard -> Project Settings -> API Keys into .env as SUPABASE_SECRET_KEY.",
            )
        return ok


def _use_db_table() -> bool:
    """Return True when Postgres table app_documents should be used for JSON documents."""
    if SUPABASE_STORAGE_MODE == "bucket":
        return False
    if SUPABASE_STORAGE_MODE in ("table", "database"):
        return True
    if not _ensure_auth_probed():
        # app_documents is only reachable with the secret (service-role) key.
        return False
    now = time.time()
    avail = _TABLE_STATE.get("available")
    checked_at = float(_TABLE_STATE.get("checkedAt") or 0.0)
    if avail is True:
        return True
    if avail is False and (now - checked_at) < 60.0:
        return False
    try:
        resp = _get_session().get(
            f"{SUPABASE_URL}/rest/v1/{quote(SUPABASE_DB_TABLE, safe='')}?select=path&limit=1",
            headers=_auth_headers(),
            timeout=10,
        )
        ok = resp.ok
        _TABLE_STATE["available"] = ok
        _TABLE_STATE["checkedAt"] = now
        if ok:
            _set_auth_state("secret", True, True, None)
        return ok
    except Exception:
        _TABLE_STATE["available"] = False
        _TABLE_STATE["checkedAt"] = now
        return False


def _pg_quote(value: str) -> str:
    """Quote a value for a PostgREST filter (handles '.', ',', '(' etc.)."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _read_table_doc(clean_path: str) -> tuple[bool, Any, str]:
    """Read a single JSON document from Postgres app_documents. Returns (found, data, marker)."""
    resp = _get_session().get(
        f"{SUPABASE_URL}/rest/v1/{quote(SUPABASE_DB_TABLE, safe='')}",
        params={"path": f"eq.{clean_path}", "select": "path,data,version,updated_at", "limit": "1"},
        headers=_auth_headers(),
        timeout=15,
    )
    if not resp.ok:
        raise RuntimeError(f"Postgres table read({clean_path}) HTTP {resp.status_code}: {resp.text[:200]}")
    rows = resp.json() if resp.content else []
    if not rows:
        return False, None, ""
    row = rows[0] or {}
    marker = f"v{row.get('version', '')}:{row.get('updated_at', '')}"
    return True, row.get("data"), marker


def _read_table_docs_batch(paths: list[str]) -> dict[str, tuple[Any, str]]:
    """Read multiple JSON documents from Postgres app_documents in ONE PostgREST query."""
    clean_paths = list(dict.fromkeys([(p or "").lstrip("/") for p in paths if p]))
    if not clean_paths:
        return {}
    in_expr = "(" + ",".join(_pg_quote(p) for p in clean_paths) + ")"
    resp = _get_session().get(
        f"{SUPABASE_URL}/rest/v1/{quote(SUPABASE_DB_TABLE, safe='')}",
        params={"path": f"in.{in_expr}", "select": "path,data,version,updated_at"},
        headers=_auth_headers(),
        timeout=15,
    )
    if not resp.ok:
        raise RuntimeError(f"Postgres batch read HTTP {resp.status_code}: {resp.text[:200]}")
    rows = resp.json() if resp.content else []
    found = {}
    for row in rows or []:
        if not isinstance(row, dict) or not row.get("path"):
            continue
        p = str(row["path"]).lstrip("/")
        marker = f"v{row.get('version', '')}:{row.get('updated_at', '')}"
        found[p] = (row.get("data"), marker)
    return found


def _write_table_docs_batch(items: list[tuple[str, Any]]) -> None:
    """Upsert one or more JSON documents into Postgres app_documents in ONE PostgREST call."""
    if not items:
        return
    now_iso = datetime.now(timezone.utc).isoformat()
    dedup: dict[str, Any] = {}
    for path, payload in items:
        clean_path = (path or "").lstrip("/")
        if clean_path:
            dedup[clean_path] = payload
    rows = [{"path": p, "data": val, "updated_at": now_iso} for p, val in dedup.items()]
    resp = _get_session().post(
        f"{SUPABASE_URL}/rest/v1/{quote(SUPABASE_DB_TABLE, safe='')}",
        params={"on_conflict": "path"},
        json=rows,
        headers=_auth_headers({
            "Content-Type": "application/json",
            "Prefer": "resolution=merge-duplicates,return=minimal",
        }),
        timeout=20,
    )
    if not resp.ok:
        raise RuntimeError(f"Postgres table upsert HTTP {resp.status_code}: {resp.text[:200]}")
    _set_auth_state("secret", True, True, None)
    now = time.time()
    marker = f"w:{now_iso}"
    with _CACHE_LOCK:
        for p, val in dedup.items():
            _JSON_CACHE[p] = (now, marker, _json_clone(val))
    _bump_sync_version("local_write", {"paths": list(dedup.keys())})


def _read_storage_bucket_json_raw(clean_path: str, default: Any = None, cached_etag: str = "", cached_val: Any = None, has_cached: bool = False) -> Any:
    _ensure_auth_probed()
    cond_hdrs = {"Cache-Control": "no-cache"}
    if cached_etag and not cached_etag.startswith(("v", "w:")):
        cond_hdrs["If-None-Match"] = cached_etag

    if _SUPABASE_AUTH_STATE.get("mode") == "publishable-readonly":
        pub_url = f"{SUPABASE_PUBLIC_BASE}/{quote(clean_path, safe='/')}"
        resp = _get_session().get(pub_url, headers=cond_hdrs, timeout=15)
    else:
        url = f"{SUPABASE_URL}/storage/v1/object/{quote(SUPABASE_BUCKET, safe='')}/{quote(clean_path, safe='/')}"
        resp = _get_session().get(
            url,
            headers=_auth_headers(cond_hdrs),
            timeout=15,
        )
        if _is_auth_rejection(resp):
            _set_auth_state(
                "publishable-readonly",
                False,
                False,
                f"Supabase secret key rejected (HTTP {resp.status_code}). Running in read-only mode until SUPABASE_SECRET_KEY is updated.",
            )
            pub_url = f"{SUPABASE_PUBLIC_BASE}/{quote(clean_path, safe='/')}"
            resp = _get_session().get(pub_url, headers=cond_hdrs, timeout=15)

    if resp.status_code == 304 and has_cached:
        with _CACHE_LOCK:
            _JSON_CACHE[clean_path] = (time.time(), cached_etag, cached_val)
        return _json_clone(cached_val)

    if resp.status_code == 404 or (
        resp.status_code == 400 and ("not_found" in resp.text or "Object not found" in resp.text)
    ):
        val = copy.deepcopy(default)
        with _CACHE_LOCK:
            _JSON_CACHE[clean_path] = (time.time(), "", copy.deepcopy(val))
        return val
    if not resp.ok:
        raise RuntimeError(f"Supabase read_bucket_json({clean_path}) HTTP {resp.status_code}: {resp.text[:200]}")

    new_etag = (resp.headers.get("ETag") or "").strip()
    parsed = resp.json() if resp.content else copy.deepcopy(default)
    with _CACHE_LOCK:
        _JSON_CACHE[clean_path] = (time.time(), new_etag, parsed)
    if new_etag and cached_etag and new_etag != cached_etag:
        _bump_sync_version("remote_update", {"path": clean_path})
    return _json_clone(parsed)


def _write_storage_bucket_json_raw(clean_path: str, payload) -> dict:
    url = f"{SUPABASE_URL}/storage/v1/object/{quote(SUPABASE_BUCKET, safe='')}/{quote(clean_path, safe='/')}"
    body_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    extra_hdrs = {
        "Content-Type": "application/json",
        "Cache-Control": "no-cache",
        "x-upsert": "true",
    }
    resp = _get_session().post(
        url,
        data=body_bytes,
        headers=_auth_headers(extra_hdrs),
        timeout=20,
    )
    if _is_auth_rejection(resp) and SUPABASE_PUBLISHABLE_KEY:
        resp = _get_session().post(
            url,
            data=body_bytes,
            headers=_publishable_headers(extra_hdrs),
            timeout=20,
        )
        if resp.ok:
            _set_auth_state("publishable-readwrite", True, False, None)
    elif resp.ok:
        _set_auth_state("secret", True, True, None)
    if not resp.ok:
        raise RuntimeError(f"Supabase write_bucket_json({clean_path}) HTTP {resp.status_code}: {resp.text[:200]}")

    new_etag = (resp.headers.get("ETag") or "").strip()
    with _CACHE_LOCK:
        _JSON_CACHE[clean_path] = (time.time(), new_etag, _json_clone(payload))
    return resp.json() if resp.content else {"Key": f"{SUPABASE_BUCKET}/{clean_path}"}


_LOCAL_STORE_LOCK = threading.RLock()
_LOCAL_PENDING_SYNC: set[str] = set()
_LOCAL_PENDING_MTIME: dict[str, float] = {"mtime": -1.0}
_DOC_MISSING = object()


def _clean_doc_path(path: str) -> str:
    return (path or "").strip().lstrip("/")


def _local_doc_file(path: str) -> str:
    clean = _clean_doc_path(path).replace("\\", "/")
    base_abs = os.path.abspath(LOCAL_DOC_DIR)
    target = os.path.abspath(os.path.normpath(os.path.join(base_abs, *([p for p in clean.split("/") if p] or ["_root.json"]))))
    if os.path.commonpath([base_abs, target]) != base_abs:
        raise ValueError(f"Invalid local document path: {path}")
    return target


def _refresh_pending_sync_manifest() -> set[str]:
    with _LOCAL_STORE_LOCK:
        try:
            if not os.path.isfile(LOCAL_PENDING_SYNC_FILE):
                if _LOCAL_PENDING_MTIME["mtime"] != -1.0:
                    _LOCAL_PENDING_SYNC.clear()
                    _LOCAL_PENDING_MTIME["mtime"] = -1.0
                return set(_LOCAL_PENDING_SYNC)
            cur_mtime = os.path.getmtime(LOCAL_PENDING_SYNC_FILE)
            if cur_mtime != _LOCAL_PENDING_MTIME["mtime"]:
                with open(LOCAL_PENDING_SYNC_FILE, "r", encoding="utf-8") as fh:
                    raw = json.load(fh)
                if isinstance(raw, list):
                    _LOCAL_PENDING_SYNC.clear()
                    _LOCAL_PENDING_SYNC.update(_clean_doc_path(p) for p in raw if isinstance(p, str) and p.strip())
                _LOCAL_PENDING_MTIME["mtime"] = cur_mtime
        except Exception:
            pass
        return set(_LOCAL_PENDING_SYNC)


def _save_pending_sync_manifest() -> None:
    try:
        os.makedirs(LOCAL_DATA_DIR, exist_ok=True)
        tmp_path = f"{LOCAL_PENDING_SYNC_FILE}.tmp.{threading.get_ident()}"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(sorted(_LOCAL_PENDING_SYNC), fh, indent=2, ensure_ascii=False)
        os.replace(tmp_path, LOCAL_PENDING_SYNC_FILE)
        _LOCAL_PENDING_MTIME["mtime"] = os.path.getmtime(LOCAL_PENDING_SYNC_FILE)
    except OSError:
        pass


def _local_read_doc(path: str):
    try:
        fpath = _local_doc_file(path)
    except ValueError:
        return _DOC_MISSING
    if not os.path.isfile(fpath):
        return _DOC_MISSING
    try:
        with _LOCAL_STORE_LOCK:
            with open(fpath, "r", encoding="utf-8") as fh:
                return json.load(fh)
    except Exception:
        return _DOC_MISSING


def _local_write_doc(path: str, payload) -> None:
    try:
        fpath = _local_doc_file(path)
        os.makedirs(os.path.dirname(fpath), exist_ok=True)
        tmp_path = f"{fpath}.tmp.{threading.get_ident()}"
        with _LOCAL_STORE_LOCK:
            with open(tmp_path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False)
            os.replace(tmp_path, fpath)
    except OSError:
        pass


def _local_delete_doc(path: str) -> None:
    try:
        fpath = _local_doc_file(path)
    except ValueError:
        return
    with _LOCAL_STORE_LOCK:
        try:
            if os.path.isfile(fpath):
                os.remove(fpath)
        except OSError:
            pass


def _local_doc_marker(path: str) -> str:
    try:
        fpath = _local_doc_file(path)
        if os.path.isfile(fpath):
            return f"local:{os.path.getmtime(fpath)}"
    except Exception:
        pass
    return f"local:{time.time_ns()}"


def sync_pending_local_documents() -> dict:
    """Push any locally queued JSON documents to Supabase Postgres / Storage once auth is restored."""
    _AUTH_PROBE.update({"done": False, "checkedAt": 0.0})
    _TABLE_STATE.update({"available": None, "checkedAt": 0.0})
    db_ok = _use_db_table()
    pending_paths = sorted(_refresh_pending_sync_manifest())
    if not pending_paths:
        return {"success": True, "synced": 0, "remaining": 0, "databaseConnected": db_ok, "errors": []}

    items: list[tuple[str, Any]] = []
    empty_paths: list[str] = []
    for p in pending_paths:
        doc = _local_read_doc(p)
        if doc is _DOC_MISSING:
            empty_paths.append(p)
        else:
            items.append((p, doc))

    wrote_db = False
    wrote_bucket = False
    errors: list[str] = []
    if items:
        if db_ok:
            try:
                _write_table_docs_batch(items)
                wrote_db = True
            except Exception as exc:
                errors.append(str(exc))
        if not wrote_db or SUPABASE_MIRROR_TO_BUCKET:
            b_ok = True
            for p, d in items:
                try:
                    _write_storage_bucket_json_raw(p, d)
                except Exception as exc:
                    b_ok = False
                    errors.append(str(exc))
                    break
            if b_ok:
                wrote_bucket = True

    synced_paths = list(empty_paths)
    if wrote_db or wrote_bucket:
        synced_paths.extend(p for p, _ in items)

    if synced_paths:
        with _LOCAL_STORE_LOCK:
            for p in synced_paths:
                _local_delete_doc(p)
                _LOCAL_PENDING_SYNC.discard(p)
            _save_pending_sync_manifest()
        _notify_peer_modules(synced_paths)

    remaining = len(_refresh_pending_sync_manifest())
    return {
        "success": remaining == 0 or (wrote_db or wrote_bucket),
        "synced": len(items) if (wrote_db or wrote_bucket) else 0,
        "remaining": remaining,
        "databaseConnected": db_ok,
        "errors": errors,
    }


def read_bucket_json(full_path: str, default: Any = None, force_refresh: bool = False) -> Any:
    clean_path = (full_path or "").lstrip("/")
    if clean_path in _refresh_pending_sync_manifest():
        local_val = _local_read_doc(clean_path)
        if local_val is not _DOC_MISSING:
            with _CACHE_LOCK:
                _JSON_CACHE[clean_path] = (time.time(), _local_doc_marker(clean_path), local_val)
            return _json_clone(local_val)

    now = time.time()
    cached_etag = ""
    cached_val = None
    has_cached = False
    with _CACHE_LOCK:
        cached = _JSON_CACHE.get(clean_path)
        if cached is not None:
            has_cached = True
            cached_ts, cached_etag, cached_val = cached
            if not force_refresh and (now - cached_ts) < _JSON_TTL:
                return _json_clone(cached_val)

    if _use_db_table():
        try:
            found, data, marker = _read_table_doc(clean_path)
            if found:
                parsed = data if data is not None else copy.deepcopy(default)
                with _CACHE_LOCK:
                    _JSON_CACHE[clean_path] = (time.time(), marker, parsed)
                if marker and cached_etag and marker != cached_etag:
                    _bump_sync_version("remote_update", {"path": clean_path})
                return _json_clone(parsed)
        except Exception:
            if SUPABASE_STORAGE_MODE in ("table", "database"):
                local_val = _local_read_doc(clean_path)
                if local_val is not _DOC_MISSING:
                    return _json_clone(local_val)
                raise

    try:
        val = _read_storage_bucket_json_raw(
            clean_path,
            default=default,
            cached_etag=cached_etag,
            cached_val=cached_val,
            has_cached=has_cached,
        )
        if val == default:
            local_val = _local_read_doc(clean_path)
            if local_val is not _DOC_MISSING:
                return _json_clone(local_val)
        return val
    except Exception:
        local_val = _local_read_doc(clean_path)
        if local_val is not _DOC_MISSING:
            return _json_clone(local_val)
        if has_cached:
            return _json_clone(cached_val)
        return copy.deepcopy(default)


def write_bucket_json(full_path: str, payload) -> dict:
    clean_path = (full_path or "").lstrip("/")
    payload = _prepare_payload_for_write(payload, clean_path)
    wrote_db = False
    wrote_bucket = False
    if _use_db_table():
        try:
            _write_table_docs_batch([(clean_path, payload)])
            wrote_db = True
        except Exception:
            wrote_db = False

    if not wrote_db or SUPABASE_MIRROR_TO_BUCKET:
        try:
            _write_storage_bucket_json_raw(clean_path, payload)
            wrote_bucket = True
        except Exception:
            wrote_bucket = False

    if not wrote_db and not wrote_bucket:
        with _LOCAL_STORE_LOCK:
            _refresh_pending_sync_manifest()
            _local_write_doc(clean_path, payload)
            _LOCAL_PENDING_SYNC.add(clean_path)
            _save_pending_sync_manifest()
        with _CACHE_LOCK:
            _JSON_CACHE[clean_path] = (time.time(), _local_doc_marker(clean_path), _json_clone(payload))
        _bump_sync_version("local_write", {"path": clean_path})
        _notify_peer_modules([clean_path])
        return {"localFallback": True, "path": clean_path}

    with _LOCAL_STORE_LOCK:
        _refresh_pending_sync_manifest()
        if clean_path in _LOCAL_PENDING_SYNC:
            _local_delete_doc(clean_path)
            _LOCAL_PENDING_SYNC.discard(clean_path)
            _save_pending_sync_manifest()
    if not wrote_db:
        _bump_sync_version("local_write", {"path": clean_path})
    _notify_peer_modules([clean_path])
    if wrote_db:
        return {"table": SUPABASE_DB_TABLE, "path": clean_path, "mirrored": wrote_bucket}
    return {"Key": f"{SUPABASE_BUCKET}/{clean_path}"}


def read_json_record(name: str, default: Any = None, force_refresh: bool = False) -> Any:
    return read_bucket_json(f"records/{name.lstrip('/')}", default=default, force_refresh=force_refresh)


def write_json_record(name: str, payload) -> dict:
    return write_bucket_json(f"records/{name.lstrip('/')}", payload)


def _parallel_read_json(spec: dict, force_refresh: bool = False) -> dict:
    if not spec:
        return {}
    out = {}
    now = time.time()
    need_fetch: dict[str, tuple[str, Any]] = {}
    prev_markers: dict[str, str] = {}
    pending_set = _refresh_pending_sync_manifest()

    with _CACHE_LOCK:
        for k, (path, default) in spec.items():
            clean_path = (path or "").lstrip("/")
            if clean_path in pending_set:
                local_val = _local_read_doc(clean_path)
                if local_val is not _DOC_MISSING:
                    _JSON_CACHE[clean_path] = (now, _local_doc_marker(clean_path), local_val)
                    out[k] = _json_clone(local_val)
                    continue
            cached = _JSON_CACHE.get(clean_path)
            if cached is not None:
                cached_ts, cached_marker, cached_val = cached
                prev_markers[clean_path] = cached_marker
                if not force_refresh and (now - cached_ts) < _JSON_TTL:
                    out[k] = _json_clone(cached_val)
                    continue
            need_fetch[k] = (clean_path, default)

    if not need_fetch:
        return out

    still_missing: dict[str, tuple[str, Any]] = {}
    if _use_db_table():
        try:
            batch = _read_table_docs_batch([p for p, _ in need_fetch.values()])
            changed_paths = []
            ts_now = time.time()
            with _CACHE_LOCK:
                for k, (clean_path, default) in need_fetch.items():
                    if clean_path in batch:
                        data, marker = batch[clean_path]
                        parsed = data if data is not None else copy.deepcopy(default)
                        _JSON_CACHE[clean_path] = (ts_now, marker, parsed)
                        out[k] = _json_clone(parsed)
                        if marker and prev_markers.get(clean_path) and marker != prev_markers[clean_path]:
                            changed_paths.append(clean_path)
                    else:
                        still_missing[k] = (clean_path, default)
            if changed_paths:
                _bump_sync_version("remote_update", {"paths": changed_paths})
        except Exception:
            if SUPABASE_STORAGE_MODE in ("table", "database"):
                raise
            still_missing = need_fetch
    else:
        still_missing = need_fetch

    if still_missing:
        with ThreadPoolExecutor(max_workers=min(8, len(still_missing))) as ex:
            futs = {
                k: ex.submit(read_bucket_json, path, default, force_refresh)
                for k, (path, default) in still_missing.items()
            }
            for k, fut in futs.items():
                out[k] = fut.result()
    return out


def _parallel_write_json(items: list) -> None:
    if not items:
        return
    items = [(path, _prepare_payload_for_write(payload, path)) for path, payload in items]
    clean_paths = [(path or "").lstrip("/") for path, _ in items if path]
    wrote_db = False
    if _use_db_table():
        try:
            _write_table_docs_batch(items)
            wrote_db = True
        except Exception:
            wrote_db = False
    if wrote_db:
        if SUPABASE_MIRROR_TO_BUCKET:
            with ThreadPoolExecutor(max_workers=min(8, len(items))) as ex:
                futs = [ex.submit(_write_storage_bucket_json_raw, (path or "").lstrip("/"), payload) for path, payload in items]
                for fut in futs:
                    try:
                        fut.result()
                    except Exception:
                        pass
        with _LOCAL_STORE_LOCK:
            _refresh_pending_sync_manifest()
            changed = False
            for p in clean_paths:
                if p in _LOCAL_PENDING_SYNC:
                    _local_delete_doc(p)
                    _LOCAL_PENDING_SYNC.discard(p)
                    changed = True
            if changed:
                _save_pending_sync_manifest()
        _notify_peer_modules(clean_paths)
        return
    with ThreadPoolExecutor(max_workers=min(8, len(items))) as ex:
        futs = [ex.submit(write_bucket_json, path, payload) for path, payload in items]
        for fut in futs:
            fut.result()


def _sanitize_campaign_dict(item: dict) -> dict:
    clean = {k: v for k, v in (item or {}).items() if k not in ("_id", "creativeDataUrl")}
    cu = clean.get("creativeUrl")
    if isinstance(cu, str) and cu.strip().lower().startswith("data:"):
        clean["creativeUrl"] = ""
    return clean


def upload_image_bytes(raw_bytes: bytes, object_key: str, content_type: str = "image/jpeg"):
    clean_key = re.sub(r"[^a-zA-Z0-9/._-]", "_", (object_key or "image.jpg").lstrip("/"))
    if clean_key.startswith("taaraa_os/") or clean_key.startswith("images/"):
        final_key = clean_key
    else:
        final_key = f"taaraa_os/{clean_key}"

    url = f"{SUPABASE_URL}/storage/v1/object/{quote(SUPABASE_BUCKET, safe='')}/{quote(final_key, safe='/')}"
    extra_hdrs = {
        "Content-Type": content_type or "image/jpeg",
        "Cache-Control": "public, max-age=31536000",
        "x-upsert": "true",
    }
    resp = _get_session().post(
        url,
        data=raw_bytes,
        headers=_auth_headers(extra_hdrs),
        timeout=30,
    )
    if _is_auth_rejection(resp) and SUPABASE_PUBLISHABLE_KEY:
        resp = _get_session().post(
            url,
            data=raw_bytes,
            headers=_publishable_headers(extra_hdrs),
            timeout=30,
        )
    if resp.ok:
        with _CACHE_LOCK:
            _IMG_LIST_CACHE["ts"] = 0.0
            _IMG_LIST_CACHE["data"] = None
        public_url = f"{SUPABASE_PUBLIC_BASE}/{quote(final_key, safe='/')}"
        return True, public_url, final_key, None
    return False, None, final_key, f"Supabase Storage HTTP {resp.status_code}: {resp.text[:200]}"


def delete_objects(prefixes: list[str]) -> tuple[bool, str | None]:
    clean = [p.lstrip("/") for p in (prefixes or []) if p]
    if not clean:
        return True, None
    resp = _get_session().delete(
        f"{SUPABASE_URL}/storage/v1/object/{quote(SUPABASE_BUCKET, safe='')}",
        json={"prefixes": clean},
        headers=_auth_headers({"Content-Type": "application/json"}),
        timeout=15,
    )
    if _is_auth_rejection(resp) and SUPABASE_PUBLISHABLE_KEY:
        resp = _get_session().delete(
            f"{SUPABASE_URL}/storage/v1/object/{quote(SUPABASE_BUCKET, safe='')}",
            json={"prefixes": clean},
            headers=_publishable_headers({"Content-Type": "application/json"}),
            timeout=15,
        )
    with _CACHE_LOCK:
        for p in clean:
            _JSON_CACHE.pop(p, None)
            if p.startswith("records/"):
                _JSON_CACHE.pop(p[len("records/"):], None)
        _IMG_LIST_CACHE["ts"] = 0.0
        _IMG_LIST_CACHE["data"] = None
    if resp.ok:
        return True, None
    return False, f"Supabase DELETE HTTP {resp.status_code}: {resp.text[:200]}"


# ---------------------------------------------------------------------------
# Inline (base64 data: URL) image handling
# ---------------------------------------------------------------------------
# Some workflow steps store proof photos as multi-hundred-KB base64 data URLs
# inside board_workflow.json / app_state.json. Shipping them in every live-sync
# response made /api/db/fast-state ~3.6 MB per poll. Responses now carry a short,
# content-addressed URL (/api/db/inline-image/<token>) instead, and writes turn
# those URLs back into the real image (or a Supabase Storage URL once writable),
# so stored data is never lost or replaced by a server-local link.

_INLINE_IMG_MIN_CHARS = 2048
_INLINE_IMG_ROUTE = "/api/db/inline-image/"
_INLINE_IMG_RE = re.compile(r"^data:(image/[a-zA-Z0-9.+-]+);base64,", re.IGNORECASE)
_INLINE_TOKEN_RE = re.compile(r"/api/db/inline-image/([a-f0-9]{24}\.[a-z0-9]+)")
_INLINE_IMG_LOCK = threading.Lock()
_INLINE_IMG_STORE: dict[str, str] = {}      # token -> original data URL
_INLINE_IMG_OFFLOADED: dict[str, str] = {}  # token -> public Supabase Storage URL
_INLINE_IMG_MAX = 512
_INLINE_REPOPULATING = threading.Event()

_MIME_EXT = {"image/jpeg": "jpg", "image/jpg": "jpg", "image/png": "png", "image/webp": "webp", "image/gif": "gif"}


def _is_inline_image(val) -> bool:
    return isinstance(val, str) and len(val) >= _INLINE_IMG_MIN_CHARS and bool(_INLINE_IMG_RE.match(val))


def _register_inline_image(data_url: str) -> str:
    m = _INLINE_IMG_RE.match(data_url)
    mime = (m.group(1) if m else "image/jpeg").lower()
    token = f"{hashlib.sha1(data_url.encode('utf-8')).hexdigest()[:24]}.{_MIME_EXT.get(mime, 'img')}"
    with _INLINE_IMG_LOCK:
        if token not in _INLINE_IMG_STORE:
            if len(_INLINE_IMG_STORE) >= _INLINE_IMG_MAX:
                _INLINE_IMG_STORE.pop(next(iter(_INLINE_IMG_STORE)))
            _INLINE_IMG_STORE[token] = data_url
    return token


def slim_inline_images(obj: Any) -> Any:
    """Return a copy of obj with large base64 images replaced by short URLs."""
    if isinstance(obj, dict):
        return {k: slim_inline_images(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [slim_inline_images(v) for v in obj]
    if _is_inline_image(obj):
        token = _register_inline_image(obj)
        return _INLINE_IMG_OFFLOADED.get(token) or f"{_INLINE_IMG_ROUTE}{token}"
    return obj


def _repopulate_inline_store() -> None:
    """Rebuild token -> image map from the source documents (e.g. after a restart)."""
    if _INLINE_REPOPULATING.is_set():
        return
    _INLINE_REPOPULATING.set()
    try:
        for loader in (load_app_state, load_workspace, load_board_signals):
            try:
                slim_inline_images(loader(False))
            except Exception:
                pass
        with _CACHE_LOCK:
            cached_docs = [entry[2] for entry in _JSON_CACHE.values()]
        for doc in cached_docs:
            slim_inline_images(doc)
    finally:
        _INLINE_REPOPULATING.clear()


def _lookup_inline_token(token: str) -> str | None:
    with _INLINE_IMG_LOCK:
        hit = _INLINE_IMG_STORE.get(token)
    if hit is None and token not in _INLINE_IMG_OFFLOADED:
        _repopulate_inline_store()
        with _INLINE_IMG_LOCK:
            hit = _INLINE_IMG_STORE.get(token)
    return hit


def _offload_inline_image(data_url: str) -> str:
    """Upload a base64 image to Supabase Storage and return its public URL (or the data URL on failure)."""
    token = _register_inline_image(data_url)
    if token in _INLINE_IMG_OFFLOADED:
        return _INLINE_IMG_OFFLOADED[token]
    if not _ensure_auth_probed():
        return data_url
    try:
        m = _INLINE_IMG_RE.match(data_url)
        mime = (m.group(1) if m else "image/jpeg").lower()
        raw = base64.b64decode(data_url[m.end():] if m else data_url.split(",", 1)[-1])
        ok, public_url, _key, _err = upload_image_bytes(raw, f"taaraa_os/inline/{token}", mime)
        if ok and public_url:
            _INLINE_IMG_OFFLOADED[token] = public_url
            return public_url
    except Exception:
        pass
    return data_url


def _prepare_payload_for_write(payload: Any, path: str = "") -> Any:
    """Resolve inline-image URLs back to real images and offload base64 images to Storage before saving."""

    def _walk(v):
        if isinstance(v, dict):
            return {k: _walk(x) for k, x in v.items()}
        if isinstance(v, list):
            return [_walk(x) for x in v]
        if isinstance(v, str):
            if _INLINE_IMG_ROUTE in v:
                m = _INLINE_TOKEN_RE.search(v)
                token = m.group(1) if m else ""
                if token in _INLINE_IMG_OFFLOADED:
                    return _INLINE_IMG_OFFLOADED[token]
                original = _lookup_inline_token(token) if token else None
                if original is None:
                    # Unknown token: never persist a server-local link. None lets the
                    # workflow merge keep whatever image is already stored.
                    return None
                return _offload_inline_image(original)
            if _is_inline_image(v):
                return _offload_inline_image(v)
        return v

    try:
        return _walk(payload)
    except Exception:
        return payload


def _is_real_creative_url(url: Any) -> bool:
    return bool(url and isinstance(url, str) and url.strip() and not url.strip().lower().startswith("data:image/svg+xml"))


DAILY_SLOT_KEYS = {
    1: "iboxMorning",
    2: "iboxEvening",
    3: "proofRunnerMorning",
    4: "proofRunnerEvening",
}
DAILY_SLOT_NUMS = {v: k for k, v in DAILY_SLOT_KEYS.items()}


def _normalize_daily_slot(slot=None, slot_key: str | None = None) -> tuple[int, str]:
    sk = (slot_key or "").strip()
    if sk in DAILY_SLOT_NUMS:
        return DAILY_SLOT_NUMS[sk], sk
    try:
        sn = int(slot or 1)
    except Exception:
        sn = 1
    if sn not in DAILY_SLOT_KEYS:
        sn = 1
    return sn, DAILY_SLOT_KEYS[sn]


def _extract_image_metadata(key: str):
    clean_key = (key or "").lstrip("/")
    parts = [p for p in clean_key.split("/") if p]
    filename = parts[-1] if parts else ""
    lower_name = filename.lower()
    lower_key = clean_key.lower()
    lower_parts = [p.lower() for p in parts[:-1]]

    slot = ""
    m_slot = re.search(r"(?:^|[_\-/])(?:slot|space)?([1-4])(?:[_\-.]|$)", lower_name)
    if m_slot:
        slot = m_slot.group(1)
    else:
        for s_num in ("1", "2", "3", "4"):
            if f"_slot{s_num}_" in lower_name or f"_space{s_num}_" in lower_name or f"slot{s_num}" in lower_key or f"space{s_num}" in lower_key:
                slot = s_num
                break

    day = ""
    m_day = re.search(r"(?:^|[_\-/])day0?([1-9]\d*)(?:[_\-.]|$)", lower_name)
    if m_day:
        day = str(int(m_day.group(1)))

    role = ""
    campaign_id = ""
    if "daily_audit" in lower_parts or "ibox" in lower_parts or (day and slot in ("1", "2", "3", "4")):
        kind = "daily_audit"
    elif "creative" in lower_parts or "brand_creative" in lower_parts:
        kind = "creative"
    else:
        kind = "stakeholder"

    for idx, seg in enumerate(parts[:-1]):
        norm_r = normalize_role(seg)
        if norm_r:
            role = norm_r
            if idx > 0 and parts[idx - 1].lower() not in {"images", "taaraa_os", "stakeholders", "media", "campaigns"}:
                campaign_id = parts[idx - 1]
            break
    if not role and kind == "stakeholder":
        for known in ("proof-runner", "proof_runner", "fabricator", "printer", "logistics", "installer"):
            if lower_name.startswith(known):
                role = normalize_role(known)
                break
    if not campaign_id:
        for seg in parts[:-1]:
            if seg.upper().startswith("CMP-") or seg.upper().startswith("IND-"):
                campaign_id = seg
                break

    return filename, role, campaign_id, slot, kind, day


def _list_prefix_recursive(prefix: str, depth: int = 0) -> list[dict]:
    if depth == 0:
        _ensure_auth_probed()
    if depth > 6 or _SUPABASE_AUTH_STATE.get("mode") == "publishable-readonly":
        return []
    resp = _SESSION.post(
        f"{SUPABASE_URL}/storage/v1/object/list/{quote(SUPABASE_BUCKET, safe='')}",
        json={
            "prefix": prefix,
            "limit": 200,
            "offset": 0,
            "sortBy": {"column": "updated_at", "order": "desc"},
        },
        headers=_auth_headers({"Content-Type": "application/json"}),
        timeout=12,
    )
    if not resp.ok:
        return []
    rows = resp.json() if resp.content else []
    if not isinstance(rows, list):
        return []

    collected = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = (row.get("name") or "").strip("/")
        if not name or name == ".emptyFolderPlaceholder":
            continue
        full_key = f"{prefix}/{name}" if prefix else name
        if row.get("id") is None:
            if depth == 0 and name in ("records", "json_db"):
                continue
            collected.extend(_list_prefix_recursive(full_key, depth + 1))
        else:
            ts = row.get("updated_at") or row.get("created_at") or ""
            collected.append({"key": full_key, "lastModified": ts})
    return collected


def build_image_index(raw_items: list[dict]) -> dict:
    entries = []
    for item in raw_items or []:
        key_text = (item.get("key") or "").lstrip("/")
        if not key_text or key_text.startswith(("records/", "json_db/")):
            continue
        if key_text.lower().endswith((".json", ".txt")):
            continue
        filename, role, campaign_id, slot, kind, day = _extract_image_metadata(key_text)
        url = f"{SUPABASE_PUBLIC_BASE}/{quote(key_text, safe='/')}"
        entries.append({
            "key": key_text,
            "filename": filename,
            "url": url,
            "role": role,
            "campaignId": campaign_id,
            "slot": slot,
            "kind": kind,
            "day": day,
            "lastModified": item.get("lastModified") or "",
        })

    entries.sort(key=lambda it: it.get("lastModified") or "", reverse=True)
    by_campaign_role: dict = {}
    by_campaign_creative: dict = {}
    by_campaign_daily_audit: dict = {}
    by_role: dict = {}
    by_filename: dict = {}
    for item in entries:
        fn = item["filename"]
        role = item["role"]
        cid = item["campaignId"]
        slot = item["slot"]
        day = item["day"]
        url = item["url"]
        if fn and fn not in by_filename:
            by_filename[fn] = url
        if item.get("kind") == "creative" and cid and cid not in by_campaign_creative:
            by_campaign_creative[cid] = url
        if item.get("kind") == "daily_audit" and cid and day and slot in ("1", "2", "3", "4"):
            d_map = by_campaign_daily_audit.setdefault(cid, {}).setdefault(day, {})
            if slot not in d_map:
                d_map[slot] = url
            sk = DAILY_SLOT_KEYS.get(int(slot))
            if sk and sk not in d_map:
                d_map[sk] = url
        if role and slot in ("1", "2"):
            r_map = by_role.setdefault(role, {})
            if slot not in r_map:
                r_map[slot] = url
            if cid:
                c_map = by_campaign_role.setdefault(cid, {}).setdefault(role, {})
                if slot not in c_map:
                    c_map[slot] = url

    return {
        "count": len(entries),
        "publicUrl": SUPABASE_PUBLIC_BASE,
        "byCampaignRole": by_campaign_role,
        "byCampaignCreative": by_campaign_creative,
        "byCampaignDailyAudit": by_campaign_daily_audit,
        "byRole": by_role,
        "byFilename": by_filename,
        "objects": entries[:500],
    }


def _collect_known_supabase_image_keys() -> list[dict]:
    """Fallback image index synthesis from persisted JSON records when bucket listing is unavailable."""
    seen: set[str] = set()
    items: list[dict] = []
    marker = f"/storage/v1/object/public/{SUPABASE_BUCKET}/"

    def _add_url(u, ts=""):
        if not isinstance(u, str) or marker not in u:
            return
        key = u.split(marker, 1)[1].split("?", 1)[0].lstrip("/")
        if key and key not in seen:
            seen.add(key)
            items.append({"key": key, "lastModified": ts or ""})

    try:
        app_state = read_json_record("app_state.json", default={}, force_refresh=False) or {}
        bw = app_state.get("boardWorkflow") if isinstance(app_state, dict) else {}
        if isinstance(bw, dict):
            for entry in bw.values():
                if not isinstance(entry, dict):
                    continue
                ts = str(entry.get("updatedAt") or "")
                _add_url(entry.get("creativeUrl"), ts)
                _add_url(entry.get("brandCreativeUrl"), ts)
                steps = entry.get("steps")
                if isinstance(steps, dict):
                    for st in steps.values():
                        if isinstance(st, dict):
                            _add_url(st.get("space1Image"), st.get("uploadedAt") or ts)
                            _add_url(st.get("space2Image"), st.get("uploadedAt") or ts)
        creatives = app_state.get("brandCreativesMap") if isinstance(app_state, dict) else {}
        if isinstance(creatives, dict):
            for cr in creatives.values():
                if isinstance(cr, dict):
                    _add_url(cr.get("imageUrl") or cr.get("supabaseUrl"), cr.get("uploadedAt") or "")
    except Exception:
        pass
    try:
        proofs = read_json_record("stakeholder_proofs.json", default=[], force_refresh=False) or []
        for p in proofs:
            if isinstance(p, dict):
                _add_url(p.get("imageUrl") or p.get("supabaseUrl"), p.get("createdAt") or "")
    except Exception:
        pass
    return items


def _refresh_image_index_sync() -> dict:
    now = time.time()
    try:
        raw_items = _list_prefix_recursive("", depth=0)
        if not raw_items:
            raw_items = _collect_known_supabase_image_keys()
        parsed = build_image_index(raw_items)
        result = {
            "success": True,
            "connected": True,
            "status": 200,
            "bucket": SUPABASE_BUCKET,
            "authMode": _SUPABASE_AUTH_STATE.get("mode", "unknown"),
            **parsed,
        }
        with _CACHE_LOCK:
            _IMG_LIST_CACHE["ts"] = time.time()
            _IMG_LIST_CACHE["data"] = result
            _IMG_LIST_CACHE["refreshing"] = False
        return result
    except Exception as err:
        with _CACHE_LOCK:
            _IMG_LIST_CACHE["refreshing"] = False
        return {
            "success": False,
            "connected": False,
            "status": 500,
            "bucket": SUPABASE_BUCKET,
            "publicUrl": SUPABASE_PUBLIC_BASE,
            "count": 0,
            "byCampaignRole": {},
            "byCampaignCreative": {},
            "byCampaignDailyAudit": {},
            "byRole": {},
            "byFilename": {},
            "objects": [],
            "error": str(err),
        }


def list_image_objects(force_refresh: bool = False) -> dict:
    now = time.time()
    if not force_refresh:
        with _CACHE_LOCK:
            cached = _IMG_LIST_CACHE.get("data")
            age = now - float(_IMG_LIST_CACHE.get("ts") or 0.0)
            if cached is not None:
                if age < _IMG_TTL:
                    return cached
                # Stale-while-revalidate: return cached index instantly and refresh in background
                if not _IMG_LIST_CACHE.get("refreshing") and not _IS_SERVERLESS:
                    _IMG_LIST_CACHE["refreshing"] = True
                    threading.Thread(target=_refresh_image_index_sync, daemon=True).start()
                    return cached
    return _refresh_image_index_sync()


def compact_bucket_index(force_refresh: bool = False) -> dict:
    try:
        data = list_image_objects(force_refresh=force_refresh)
        return {
            "connected": bool(data.get("connected")),
            "bucket": data.get("bucket", SUPABASE_BUCKET),
            "publicUrl": data.get("publicUrl", SUPABASE_PUBLIC_BASE),
            "count": int(data.get("count", 0)),
            "byCampaignRole": data.get("byCampaignRole") or {},
            "byCampaignCreative": data.get("byCampaignCreative") or {},
            "byCampaignDailyAudit": data.get("byCampaignDailyAudit") or {},
            "byRole": data.get("byRole") or {},
            "byFilename": data.get("byFilename") or {},
        }
    except Exception:
        return {
            "connected": False,
            "bucket": SUPABASE_BUCKET,
            "publicUrl": SUPABASE_PUBLIC_BASE,
            "count": 0,
            "byCampaignRole": {},
            "byCampaignCreative": {},
            "byCampaignDailyAudit": {},
            "byRole": {},
            "byFilename": {},
        }


# ---------------------------------------------------------------------------
# Sequential Board Workflow Helpers
# ---------------------------------------------------------------------------

def _build_empty_board_steps() -> dict:
    return {
        m["role"]: {
            "step": m["step"],
            "role": m["role"],
            "label": m["label"],
            "processLabel": m["processLabel"],
            "status": "pending",
            "space1Image": None,
            "space2Image": None,
            "signalId": None,
            "uploadedAt": None,
            "completedAt": None,
            "completedBy": None,
        }
        for m in BOARD_PROCESS_SEQUENCE
    }


def _merge_step(s_a: dict | None, s_b: dict | None, a_newer: bool) -> dict:
    sa = s_a if isinstance(s_a, dict) else {}
    sb_step = s_b if isinstance(s_b, dict) else {}
    wa = _STATUS_WEIGHT.get(str(sa.get("status") or "").lower(), 0)
    wb = _STATUS_WEIGHT.get(str(sb_step.get("status") or "").lower(), 0)
    if wa > wb:
        primary, secondary = sa, sb_step
    elif wb > wa:
        primary, secondary = sb_step, sa
    else:
        primary, secondary = (sa, sb_step) if a_newer else (sb_step, sa)

    merged = {**secondary, **primary}
    for field in (
        "space1Image",
        "space2Image",
        "space1IsR2",
        "space2IsR2",
        "space1ObjectKey",
        "space2ObjectKey",
        "space1Provider",
        "space2Provider",
        "space1Note",
        "space2Note",
        "signalId",
        "uploadedAt",
        "completedAt",
        "completedBy",
    ):
        if not merged.get(field) and secondary.get(field):
            merged[field] = secondary.get(field)
    return merged


def merge_board_workflow_maps(map_a: dict | None, map_b: dict | None) -> dict:
    a = map_a if isinstance(map_a, dict) else {}
    b = map_b if isinstance(map_b, dict) else {}
    merged: dict = {}
    for cid in set(a.keys()) | set(b.keys()):
        if not cid:
            continue
        ea = _as_dict(a.get(cid))
        eb = _as_dict(b.get(cid))
        if not ea:
            merged[cid] = copy.deepcopy(eb)
            continue
        if not eb:
            merged[cid] = copy.deepcopy(ea)
            continue
        ta = str(ea.get("updatedAt") or ea.get("createdAt") or "")
        tb = str(eb.get("updatedAt") or eb.get("createdAt") or "")
        a_newer = ta >= tb
        base_entry = {**(eb if a_newer else ea), **(ea if a_newer else eb)}
        steps_a = _as_dict(ea.get("steps"))
        steps_b = _as_dict(eb.get("steps"))
        base_steps = _build_empty_board_steps()
        merged_steps = {}
        for rk in list(base_steps.keys()) + [k for k in (set(steps_a.keys()) | set(steps_b.keys())) if k not in base_steps]:
            merged_steps[rk] = {
                **(base_steps.get(rk) or {}),
                **_merge_step(steps_a.get(rk), steps_b.get(rk), a_newer),
            }
        base_entry["steps"] = merged_steps
        base_entry["campaignId"] = base_entry.get("campaignId") or cid
        base_entry["updatedAt"] = ta if a_newer else tb
        merged[cid] = base_entry
    return merged


def _pick_winning_creative_url(*candidates: Any) -> str:
    real_urls = [str(u).strip() for u in candidates if _is_real_creative_url(u)]
    for u in real_urls:
        if is_supabase_url(u):
            return u
    return real_urls[0] if real_urls else ""


def ensure_workflow_entries_for_campaigns(
    wf_map: dict | None,
    campaigns: list | None,
    agency: dict | None = None,
    brand_creatives_map: dict | None = None,
    ibox_feeds_map: dict | None = None,
) -> dict:
    merged = copy.deepcopy(wf_map) if isinstance(wf_map, dict) else {}
    ag = agency if isinstance(agency, dict) else {}
    cr_map = brand_creatives_map if isinstance(brand_creatives_map, dict) else {}
    ib_map = ibox_feeds_map if isinstance(ibox_feeds_map, dict) else {}
    now_iso = datetime.now(timezone.utc).isoformat()
    for c in campaigns or []:
        if not isinstance(c, dict) or not c.get("id"):
            continue
        cid = str(c["id"])
        existing = _as_dict(merged.get(cid))
        cr_entry = _as_dict(cr_map.get(f"id:{cid}"))
        ib_entry = _as_dict(ib_map.get(cid))
        raw_jc = str(c.get("jobCode") or existing.get("jobCode") or "").strip()
        if not raw_jc:
            raw_jc = f"JOB-{cid}" if not cid.startswith("CMP-") else f"JOB-{cid[4:]}"
        base_steps = _build_empty_board_steps()
        ex_steps = _as_dict(existing.get("steps"))
        steps = {rk: {**base_steps[rk], **_as_dict(ex_steps.get(rk))} for rk in base_steps}

        creative_url = _pick_winning_creative_url(
            c.get("creativeUrl"),
            cr_entry.get("imageUrl"),
            cr_entry.get("supabaseUrl"),
            existing.get("creativeUrl"),
            existing.get("brandCreativeUrl"),
        )
        creative_name = (
            c.get("creative")
            or cr_entry.get("fileName")
            or existing.get("creativeName")
            or existing.get("creative")
            or ""
        )
        creative_obj_key = (
            c.get("creativeObjectKey")
            or cr_entry.get("objectKey")
            or existing.get("creativeObjectKey")
            or ""
        )
        creative_uploaded_at = (
            c.get("creativeUploadedAt")
            or cr_entry.get("uploadedAt")
            or existing.get("creativeUploadedAt")
            or ""
        )
        creative_is_sb = bool(
            c.get("creativeIsSupabase")
            or cr_entry.get("isSupabase")
            or existing.get("creativeIsSupabase")
            or is_supabase_url(creative_url)
        )

        merged_entry = {
            **existing,
            "campaignId": cid,
            "jobCode": raw_jc,
            "campaignName": c.get("name") or existing.get("campaignName") or cid,
            "brandName": c.get("brand") or c.get("brandName") or existing.get("brandName") or "",
            "location": c.get("location") or existing.get("location") or "Chennai",
            "agencyName": c.get("agencyName") or existing.get("agencyName") or ag.get("name") or "Kraft Media Solutions",
            "agencyCode": c.get("agencyCode") or existing.get("agencyCode") or ag.get("code") or "AGY-4827-1936",
            "creative": creative_name,
            "creativeName": creative_name,
            "creativeUrl": creative_url,
            "brandCreativeUrl": creative_url,
            "creativeObjectKey": creative_obj_key,
            "creativeUploadedAt": creative_uploaded_at,
            "creativeIsSupabase": creative_is_sb,
            "createdAt": existing.get("createdAt") or c.get("createdAt") or now_iso,
            "updatedAt": existing.get("updatedAt") or now_iso,
            "steps": steps,
        }
        if ib_entry:
            merged_entry["ibox"] = ib_entry
            if isinstance(ib_entry.get("days"), dict):
                merged_entry["dailyProofs"] = ib_entry["days"]
        elif existing.get("ibox"):
            merged_entry["ibox"] = existing["ibox"]
        if c.get("ibox") and not merged_entry.get("ibox"):
            merged_entry["ibox"] = c["ibox"]
        merged[cid] = merged_entry
    return merged


def sync_campaigns_to_board_workflow(campaigns: list | None, agency: dict | None = None, extra_wf: dict | None = None) -> dict:
    with _LOCK:
        cur_jbw = read_bucket_json("json_db/board_workflow.json", default={}, force_refresh=True)
        cur_app = _as_dict(read_json_record("app_state.json", default={}, force_refresh=True))
        jdb_cr = read_bucket_json("json_db/brand_creatives.json", default={}, force_refresh=True)
        jdb_ib = read_bucket_json("json_db/ibox_feeds.json", default={}, force_refresh=True)
        cr_map = {
            **_as_dict(jdb_cr),
            **_as_dict(cur_app.get("brandCreativesMap")),
        }
        ib_map = {
            **_as_dict(cur_app.get("iboxFeeds")),
            **_as_dict(jdb_ib),
        }
        merged = merge_board_workflow_maps(cur_jbw, cur_app.get("boardWorkflow"))
        if isinstance(extra_wf, dict):
            merged = merge_board_workflow_maps(merged, extra_wf)
        merged = ensure_workflow_entries_for_campaigns(
            merged,
            campaigns,
            agency,
            brand_creatives_map=cr_map,
            ibox_feeds_map=ib_map,
        )
        write_bucket_json("json_db/board_workflow.json", merged)
        cur_app["boardWorkflow"] = merged
        if cr_map:
            cur_app["brandCreativesMap"] = cr_map
        if ib_map:
            cur_app["iboxFeeds"] = ib_map
        write_json_record("app_state.json", cur_app)
        write_bucket_json("json_db/app_state.json", cur_app)
        return merged


# ---------------------------------------------------------------------------
# Unified Record Helpers (mirrored across json_db/ and records/)
# ---------------------------------------------------------------------------

SAMPLE_ASSETS: list[dict[str, Any]] = [
    {"id": "OOH-CH01", "code": "CH17-01-001", "name": "Mount Road Prime Billboard", "brand": "Metro Media Outdoors", "category": "Asset", "type": "Billboard", "location": "Anna Salai, Mount Road, Chennai", "pincode": "600002", "area": "40 × 20 ft", "rate": "₹3,500/day", "amount": "3500", "days": 30, "image": "/static/images/reboard-billboard.jpg?v=20261209d"},
    {"id": "OOH-CH02", "code": "CH17-02-002", "name": "Panagal Park T. Nagar Unipole", "brand": "SouthStar OOH Assets", "category": "Asset", "type": "Unipole", "location": "Panagal Park, T. Nagar, Chennai", "pincode": "600017", "area": "30 × 15 ft", "rate": "₹2,800/day", "amount": "2800", "days": 30, "image": "/static/images/reboard-billboard.jpg?v=20261209d"},
    {"id": "OOH-CH03", "code": "CH17-03-003", "name": "OMR IT Corridor Digital LED", "brand": "Lumino DOOH Network", "category": "Asset", "type": "Digital OOH", "location": "Tidel Park Junction, OMR, Chennai", "pincode": "600113", "area": "25 × 12 ft", "rate": "₹5,200/day", "amount": "5200", "days": 30, "image": "/static/images/reboard-billboard.jpg?v=20261209d"},
    {"id": "OOH-CH04", "code": "CH17-04-004", "name": "Anna Nagar 2nd Avenue Gantry", "brand": "CityGate Outdoor", "category": "Asset", "type": "Gantry", "location": "2nd Avenue Roundtana, Anna Nagar, Chennai", "pincode": "600040", "area": "50 × 10 ft", "rate": "₹4,200/day", "amount": "4200", "days": 30, "image": "/static/images/reboard-billboard.jpg?v=20261209d"},
    {"id": "OOH-CH05", "code": "CH17-05-005", "name": "Guindy Kathipara Transit Arch", "brand": "Chennai Transit Media", "category": "Asset", "type": "Transit", "location": "Kathipara Flyover, Guindy, Chennai", "pincode": "600032", "area": "35 × 15 ft", "rate": "₹3,900/day", "amount": "3900", "days": 30, "image": "/static/images/reboard-billboard.jpg?v=20261209d"},
    {"id": "OOH-CH06", "code": "CH17-06-006", "name": "Velachery Phoenix Mall LED", "brand": "Prime Retail Screens", "category": "Asset", "type": "Mall LED", "location": "Velachery Main Road, Chennai", "pincode": "600042", "area": "20 × 12 ft", "rate": "₹4,800/day", "amount": "4800", "days": 30, "image": "/static/images/reboard-billboard.jpg?v=20261209d"},
    {"id": "OOH-CH07", "code": "CH17-07-007", "name": "Adyar LB Road Bus Shelter", "brand": "Civic Shelter Media", "category": "Asset", "type": "Bus Shelter", "location": "LB Road Signal, Adyar, Chennai", "pincode": "600020", "area": "12 × 6 ft", "rate": "₹1,200/day", "amount": "1200", "days": 30, "image": "/static/images/reboard-billboard.jpg?v=20261209d"},
    {"id": "OOH-CH08", "code": "CH17-08-008", "name": "Porur Bypass Highway Hoarding", "brand": "Highway Vision OOH", "category": "Asset", "type": "Billboard", "location": "Porur Junction Bypass, Chennai", "pincode": "600116", "area": "40 × 20 ft", "rate": "₹3,100/day", "amount": "3100", "days": 30, "image": "/static/images/reboard-billboard.jpg?v=20261209d"},
]

SAMPLE_PARTNERS: list[dict[str, Any]] = [
    {"id": "FAB-001", "category": "Fabricators", "name": "Metro Signworks & Fabricators", "contact": "Karthik Raja", "mobile": "+91 98765 43210", "email": "fab@metrosignworks.in", "location": "12 Mount Road, Chennai", "pincode": "600002", "gst": "33AABCM1234F1Z5", "service": "MS Unipole & Hoarding Frame Fabrication", "rate": "₹14,000"},
    {"id": "FAB-002", "category": "Fabricators", "name": "Shree Steel OOH Structures", "contact": "Senthil Nathan", "mobile": "+91 98401 22311", "email": "ops@shreesteelooh.in", "location": "Guindy Industrial Estate, Chennai", "pincode": "600032", "gst": "33AABCS4412F1Z2", "service": "Heavy Truss, Gantry & ACP Box Fabrication", "rate": "₹16,500"},
    {"id": "PRN-001", "category": "Printers", "name": "Chennai Print Hub", "contact": "Vignesh Babu", "mobile": "+91 98765 54321", "email": "print@chennaiprinthub.in", "location": "24 Anna Salai, Mount Road, Chennai", "pincode": "600002", "gst": "33AABCC1234A1Z5", "service": "40×20 ft Star Flex & UV Backlit Printing", "rate": "₹8,500"},
    {"id": "PRN-002", "category": "Printers", "name": "Apex Large Format Prints", "contact": "Deepa Sundar", "mobile": "+91 98409 77812", "email": "jobs@apexprints.in", "location": "Usman Road, T. Nagar, Chennai", "pincode": "600017", "gst": "33AABCA8811P1Z9", "service": "Eco-Solvent Vinyl & Anti-Glare Flex Printing", "rate": "₹7,200"},
    {"id": "LOG-001", "category": "Logistics", "name": "FastMove OOH Logistics", "contact": "Manoj Kumar", "mobile": "+91 98989 89800", "email": "ops@fastmovelogistics.in", "location": "88 GST Road, Guindy, Chennai", "pincode": "600032", "gst": "33AABCL1234A1Z6", "service": "Flatbed Crane Carrier & Site Delivery", "rate": "₹6,500"},
    {"id": "LOG-002", "category": "Logistics", "name": "SouthWay Freight & Transit", "contact": "Aravind Swamy", "mobile": "+91 97890 44120", "email": "dispatch@southwayfreight.in", "location": "Koyambedu Market Road, Chennai", "pincode": "600107", "gst": "33AABCS9921L1Z4", "service": "Metro & Inter-City OOH Material Transit", "rate": "₹5,800"},
    {"id": "INS-001", "category": "Installers", "name": "Skyline Installers Crew", "contact": "Suresh Kumar", "mobile": "+91 98765 12345", "email": "field@skylineinstallers.in", "location": "15 Usman Road, T. Nagar, Chennai", "pincode": "600017", "gst": "33AABCI1234A1Z5", "service": "40-Ton Crane Mounting & Tension Rigging", "rate": "₹11,000"},
    {"id": "INS-002", "category": "Installers", "name": "Apex Rigging & Erectors", "contact": "Prakash Vel", "mobile": "+91 98412 66540", "email": "crew@apexrigging.in", "location": "OMR Perungudi, Chennai", "pincode": "600096", "gst": "33AABCA5544I1Z1", "service": "Hoarding Erection, LED Mounting & Safety Audit", "rate": "₹9,800"},
    {"id": "PRF-001", "category": "Proof Runners", "name": "Ravi Kumar Field Audits", "contact": "Ravi Kumar", "mobile": "+91 98765 43219", "email": "ravi.audits@taaraa.in", "location": "T. Nagar, Chennai", "pincode": "600017", "gst": "33AABCP1234A1Z7", "service": "Daily QR Scan, GPS & Daylight/Night Proof Audit", "rate": "₹3,500"},
    {"id": "PRF-002", "category": "Proof Runners", "name": "Priya GeoVerify Squad", "contact": "Priya Nair", "mobile": "+91 98407 33190", "email": "verify@geoverifysquad.in", "location": "LB Road, Adyar, Chennai", "pincode": "600020", "gst": "33AABCG7788P1Z3", "service": "Multi-Angle Billboard Sightline & iSticker Audit", "rate": "₹3,200"},
]


def default_workspace() -> dict:
    return {
        "agency": {},
        "signedIn": False,
        "wallet": 0,
        "brands": [],
        "partners": copy.deepcopy(SAMPLE_PARTNERS),
        "assets": copy.deepcopy(SAMPLE_ASSETS),
        "campaigns": [],
        "orders": [],
        "cart": {},
        "lastUpdated": None,
    }


def _merge_campaigns_lists(lists: list[list], wf_map: dict | None = None) -> list:
    by_id: dict = {}
    for arr in lists:
        for item in arr or []:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            cid = str(item["id"])
            prev = by_id.get(cid)
            if not prev:
                by_id[cid] = copy.deepcopy(item)
            else:
                merged = {**prev, **item}
                if prev.get("paid") and not merged.get("paid"):
                    merged["paid"] = True
                winning_url = _pick_winning_creative_url(item.get("creativeUrl"), prev.get("creativeUrl"))
                if winning_url:
                    merged["creativeUrl"] = winning_url
                    if winning_url == prev.get("creativeUrl") and prev.get("creative") and not item.get("creative"):
                        merged["creative"] = prev.get("creative")
                    elif item.get("creative"):
                        merged["creative"] = item.get("creative")
                    elif prev.get("creative"):
                        merged["creative"] = prev.get("creative")
                merged["creativeIsSupabase"] = bool(
                    merged.get("creativeIsSupabase")
                    or prev.get("creativeIsSupabase")
                    or is_supabase_url(merged.get("creativeUrl"))
                )
                if not merged.get("creativeObjectKey") and prev.get("creativeObjectKey"):
                    merged["creativeObjectKey"] = prev["creativeObjectKey"]
                if not merged.get("creativeUploadedAt") and prev.get("creativeUploadedAt"):
                    merged["creativeUploadedAt"] = prev["creativeUploadedAt"]
                by_id[cid] = merged

    if isinstance(wf_map, dict):
        for cid, wf in wf_map.items():
            if not cid or not isinstance(wf, dict):
                continue
            wf_url = _pick_winning_creative_url(wf.get("creativeUrl"), wf.get("brandCreativeUrl"))
            wf_name = wf.get("creativeName") or wf.get("creative") or ""
            if cid not in by_id:
                by_id[cid] = {
                    "id": cid,
                    "jobCode": wf.get("jobCode") or f"JOB-{cid}",
                    "name": wf.get("campaignName") or cid,
                    "brand": wf.get("brandName") or "",
                    "location": wf.get("location") or "Chennai",
                    "agencyName": wf.get("agencyName") or "Kraft Media Solutions",
                    "agencyCode": wf.get("agencyCode") or "AGY-4827-1936",
                    "creative": wf_name,
                    "creativeUrl": wf_url,
                    "creativeObjectKey": wf.get("creativeObjectKey") or "",
                    "creativeUploadedAt": wf.get("creativeUploadedAt") or "",
                    "creativeIsSupabase": bool(wf.get("creativeIsSupabase") or is_supabase_url(wf_url)),
                    "status": "Live" if any((st or {}).get("status") in ("dispatched", "completed") for st in (wf.get("steps") or {}).values()) else "Pending",
                }
            elif wf_url and (not _is_real_creative_url(by_id[cid].get("creativeUrl")) or (is_supabase_url(wf_url) and not is_supabase_url(by_id[cid].get("creativeUrl")))):
                by_id[cid]["creativeUrl"] = wf_url
                if wf_name:
                    by_id[cid]["creative"] = wf_name
                if wf.get("creativeObjectKey"):
                    by_id[cid]["creativeObjectKey"] = wf["creativeObjectKey"]
                if wf.get("creativeUploadedAt"):
                    by_id[cid]["creativeUploadedAt"] = wf["creativeUploadedAt"]
                by_id[cid]["creativeIsSupabase"] = bool(wf.get("creativeIsSupabase") or is_supabase_url(wf_url))
    return list(by_id.values())


def _canonical_job_code(cid: str, existing_jc: str = "") -> str:
    """Return a single canonical JOB code derived from the campaign ID across all modules."""
    clean_cid = str(cid or "").strip()
    clean_jc = str(existing_jc or "").strip()
    if clean_jc and not re.match(r"^JOB-(?:FAB|PRN|LOG|INS|PRF)-", clean_jc, re.IGNORECASE):
        return clean_jc
    if not clean_cid:
        return clean_jc
    return f"JOB-{clean_cid[4:]}" if clean_cid.startswith("CMP-") else f"JOB-{clean_cid}"


def load_workspace(force_refresh: bool = False) -> dict:
    fetched = _parallel_read_json(
        {
            "rec_ws": ("records/workspace.json", {}),
            "jdb_ws": ("json_db/workspace.json", {}),
            "jdb_cmps": ("json_db/campaigns.json", []),
            "jdb_bw": ("json_db/board_workflow.json", {}),
            "rec_disp": ("records/stakeholder_dispatches.json", {}),
        },
        force_refresh=force_refresh,
    )
    rec_ws = fetched["rec_ws"]
    jdb_ws = fetched["jdb_ws"]
    jdb_cmps = fetched["jdb_cmps"]
    jdb_bw = fetched["jdb_bw"]
    rec_disp = fetched["rec_disp"]

    rw = rec_ws if isinstance(rec_ws, dict) else {}
    jw = jdb_ws if isinstance(jdb_ws, dict) else {}
    rw_ts = str(rw.get("lastUpdated") or "")
    jw_ts = str(jw.get("lastUpdated") or "")
    primary, secondary = (rw, jw) if rw_ts >= jw_ts else (jw, rw)

    base = default_workspace()
    for k in ("agency", "signedIn", "wallet", "brands", "partners", "assets", "orders", "cart", "lastUpdated"):
        val = primary.get(k)
        if val in (None, "", [], {}) and secondary.get(k) not in (None, "", [], {}):
            val = secondary.get(k)
        if val is not None:
            base[k] = val

    dispatched_camps = []
    if isinstance(rec_disp, dict):
        for d_cid, d_obj in rec_disp.items():
            if not isinstance(d_obj, dict):
                continue
            cid = str(d_obj.get("campaignId") or d_obj.get("id") or d_cid or "").strip()
            if not cid:
                continue
            dispatched_camps.append({
                "id": cid,
                "jobCode": d_obj.get("jobCode") or f"JOB-{cid.replace('CMP-', '')}",
                "name": d_obj.get("campaignName") or d_obj.get("name") or cid,
                "brand": d_obj.get("brandName") or d_obj.get("brand") or "",
                "location": d_obj.get("location") or "Chennai",
                "channel": d_obj.get("channel") or "Billboard",
                "start": d_obj.get("start") or "",
                "end": d_obj.get("end") or "",
                "budget": d_obj.get("budget") or "",
                "assetIds": d_obj.get("assetIds") or [],
                "participants": d_obj.get("participants") or [],
                "agencyName": d_obj.get("agencyName") or "",
                "agencyCode": d_obj.get("agencyCode") or "",
                "creative": d_obj.get("creative") or "",
                "creativeUrl": d_obj.get("creativeUrl") or "",
                "paid": bool(d_obj.get("paid", True)),
                "status": d_obj.get("status") or "Live",
                "pushedToStakeholders": True,
                "pushedToStakeholdersAt": d_obj.get("pushedAt") or d_obj.get("updatedAt") or "",
                "updatedAt": d_obj.get("updatedAt") or d_obj.get("pushedAt") or "",
                "stakeholderStatus": "Dispatched",
                "stakeholderRoles": d_obj.get("roles") or [],
                "roleAssignments": d_obj.get("roleAssignments") or {},
            })

    merged_camps = _merge_campaigns_lists(
        [
            secondary.get("campaigns") or [],
            primary.get("campaigns") or [],
            jdb_cmps if isinstance(jdb_cmps, list) else [],
            dispatched_camps,
        ],
        wf_map=jdb_bw if isinstance(jdb_bw, dict) else {},
    )
    for _c in merged_camps:
        if isinstance(_c, dict) and _c.get("id"):
            _c["jobCode"] = _canonical_job_code(str(_c["id"]), str(_c.get("jobCode") or ""))
    base["campaigns"] = merged_camps
    if not base.get("assets"):
        base["assets"] = copy.deepcopy(SAMPLE_ASSETS)
    if not base.get("partners"):
        base["partners"] = copy.deepcopy(SAMPLE_PARTNERS)
    return base


def save_workspace_payload(body: dict) -> tuple[dict, dict]:
    with _LOCK:
        ws = load_workspace(force_refresh=True)
        now_iso = datetime.now(timezone.utc).isoformat()
        updated_at = body.get("lastUpdated") or body.get("updatedAt") or now_iso
        if isinstance(body.get("agency"), dict):
            ws["agency"] = body["agency"]
        if "signedIn" in body:
            ws["signedIn"] = bool(body.get("signedIn", False))
        if "wallet" in body:
            ws["wallet"] = _safe_float(body.get("wallet", 0), 0.0)
        counts = {}
        for list_key in ("brands", "partners", "assets", "campaigns", "orders"):
            if list_key in body and isinstance(body.get(list_key), list):
                incoming_clean = [x for x in body[list_key] if isinstance(x, dict)]
                if list_key == "campaigns":
                    sanitized_in = [_sanitize_campaign_dict(x) for x in incoming_clean]
                    existing_ids = {str(x.get("id")) for x in (ws.get("campaigns") or []) if isinstance(x, dict) and x.get("id")}
                    new_ids = {str(x.get("id")) for x in sanitized_in if x.get("id") and str(x.get("id")) not in existing_ids}
                    merged_camps = _merge_campaigns_lists([ws.get("campaigns") or [], sanitized_in])
                    if new_ids:
                        merged_camps = (
                            [x for x in merged_camps if str(x.get("id")) in new_ids]
                            + [x for x in merged_camps if str(x.get("id")) not in new_ids]
                        )
                    ws["campaigns"] = merged_camps
                else:
                    ws[list_key] = incoming_clean
                counts[list_key] = len(ws[list_key])
        if "cart" in body:
            ws["cart"] = body.get("cart") or {}
        ws["lastUpdated"] = updated_at

        _parallel_write_json([
            ("records/workspace.json", ws),
            ("json_db/workspace.json", ws),
            ("json_db/campaigns.json", ws.get("campaigns") or []),
        ])
        sync_campaigns_to_board_workflow(ws.get("campaigns") or [], ws.get("agency"))
        return ws, counts


def save_campaign_record(
    campaign: dict,
    agency: dict | None = None,
    creative_data_url: str | None = None,
    creative_file_name: str | None = None,
) -> dict:
    """Atomically save a single campaign, optional creative image, and Board workflow state to Supabase Storage."""
    if not isinstance(campaign, dict):
        raise ValueError("campaign payload must be an object")
    cid = str(campaign.get("id") or "").strip()
    if not cid:
        raise ValueError("campaign.id is required")

    now_iso = datetime.now(timezone.utc).isoformat()
    resolved_jc = str(campaign.get("jobCode") or "").strip() or (
        f"JOB-{cid[4:]}" if cid.startswith("CMP-") else f"JOB-{cid}"
    )

    clean_camp = _sanitize_campaign_dict(campaign)
    clean_camp["id"] = cid
    clean_camp["jobCode"] = resolved_jc
    clean_camp["createdAt"] = clean_camp.get("createdAt") or now_iso
    clean_camp["updatedAt"] = now_iso

    raw_cu = campaign.get("creativeUrl")
    raw_creative_data = (
        creative_data_url
        if isinstance(creative_data_url, str) and creative_data_url.strip().lower().startswith("data:")
        else (
            raw_cu
            if isinstance(raw_cu, str) and raw_cu.strip().lower().startswith("data:")
            else ""
        )
    )
    if raw_creative_data:
        try:
            header, b64_part = raw_creative_data.split(",", 1)
            m_mime = re.match(r"data:([^;]+);", header, re.IGNORECASE)
            mime_type = m_mime.group(1) if m_mime else "image/png"
            raw_bytes = base64.b64decode(b64_part)
            ext = (mime_type.split("/")[-1] or "jpg").replace("jpeg", "jpg")
            if "+" in ext:
                ext = ext.split("+")[0]
            orig_name = (creative_file_name or clean_camp.get("creative") or f"creative.{ext}").strip()
            stem = re.sub(r"[^a-zA-Z0-9._-]", "_", orig_name.rsplit(".", 1)[0])[:48] or "creative"
            ts_ms = int(time.time() * 1000)
            obj_key = f"taaraa_os/campaigns/{cid}/creative/{stem}_{ts_ms}.{ext}"
            ok, pub_url, final_key, err = upload_image_bytes(raw_bytes, obj_key, mime_type)
            if ok and pub_url:
                clean_camp["creative"] = orig_name
                clean_camp["creativeUrl"] = pub_url
                clean_camp["creativeObjectKey"] = final_key
                clean_camp["creativeUploadedAt"] = now_iso
                clean_camp["creativeIsSupabase"] = True
        except Exception as img_err:
            print(f"[save_campaign_record] Creative upload skipped for {cid}: {img_err}")

    with _LOCK:
        fetched = _parallel_read_json(
            {
                "rec_ws": ("records/workspace.json", {}),
                "jdb_ws": ("json_db/workspace.json", {}),
                "jdb_cmps": ("json_db/campaigns.json", []),
                "jdb_bw": ("json_db/board_workflow.json", {}),
                "rec_app": ("records/app_state.json", {}),
                "jdb_cr": ("json_db/brand_creatives.json", {}),
                "jdb_ib": ("json_db/ibox_feeds.json", {}),
            },
            force_refresh=True,
        )
        rw = fetched["rec_ws"] if isinstance(fetched["rec_ws"], dict) else {}
        jw = fetched["jdb_ws"] if isinstance(fetched["jdb_ws"], dict) else {}
        rw_ts = str(rw.get("lastUpdated") or "")
        jw_ts = str(jw.get("lastUpdated") or "")
        primary, secondary = (rw, jw) if rw_ts >= jw_ts else (jw, rw)

        ws = default_workspace()
        for k in ("agency", "signedIn", "wallet", "brands", "partners", "assets", "orders", "cart", "lastUpdated"):
            val = primary.get(k)
            if val in (None, "", [], {}) and secondary.get(k) not in (None, "", [], {}):
                val = secondary.get(k)
            if val is not None:
                ws[k] = val
        if isinstance(agency, dict) and agency:
            ws["agency"] = {**_as_dict(ws.get("agency")), **agency}

        merged_camps = _merge_campaigns_lists(
            [
                secondary.get("campaigns") or [],
                primary.get("campaigns") or [],
                fetched["jdb_cmps"] if isinstance(fetched["jdb_cmps"], list) else [],
                [clean_camp],
            ],
            wf_map=fetched["jdb_bw"] if isinstance(fetched["jdb_bw"], dict) else {},
        )
        final_camp = next((x for x in merged_camps if str(x.get("id")) == cid), clean_camp)
        camps = [final_camp] + [x for x in merged_camps if str(x.get("id")) != cid]
        ws["campaigns"] = camps
        ws["lastUpdated"] = now_iso

        cur_app = _as_dict(fetched["rec_app"])
        cr_map = {
            **_as_dict(fetched["jdb_cr"]),
            **_as_dict(cur_app.get("brandCreativesMap")),
        }
        ib_map = {
            **_as_dict(cur_app.get("iboxFeeds")),
            **_as_dict(fetched["jdb_ib"]),
        }

        final_url = final_camp.get("creativeUrl") or ""
        final_is_sb = bool(final_camp.get("creativeIsSupabase") or is_supabase_url(final_url))
        brand_nm = str(final_camp.get("brand") or "").strip()
        camp_nm = str(final_camp.get("name") or cid).strip()
        if _is_real_creative_url(final_url):
            cr_entry = {
                "campaignId": cid,
                "jobCode": resolved_jc,
                "brandName": brand_nm,
                "campaignName": camp_nm,
                "fileName": final_camp.get("creative") or "Ad Creative",
                "imageUrl": final_url,
                "supabaseUrl": final_url if final_is_sb else "",
                "objectKey": final_camp.get("creativeObjectKey") or "",
                "isSupabase": final_is_sb,
                "uploadedAt": final_camp.get("creativeUploadedAt") or now_iso,
            }
            cr_map[f"id:{cid}"] = cr_entry
            if resolved_jc:
                cr_map[f"job:{resolved_jc}"] = cr_entry
            norm_b = re.sub(r"\s+", " ", brand_nm.lower()).strip()
            if norm_b:
                cr_map[f"brand:{norm_b}"] = cr_entry
            norm_c = re.sub(r"\s+", " ", camp_nm.lower()).strip()
            if norm_c:
                cr_map[f"campaign:{norm_c}"] = cr_entry

        merged_bw = merge_board_workflow_maps(
            _as_dict(fetched["jdb_bw"]),
            _as_dict(cur_app.get("boardWorkflow")),
        )
        merged_bw = ensure_workflow_entries_for_campaigns(
            merged_bw,
            camps,
            ws.get("agency"),
            brand_creatives_map=cr_map,
            ibox_feeds_map=ib_map,
        )
        prev_entry = _as_dict(merged_bw.get(cid))
        board_entry = {
            **prev_entry,
            "campaignId": cid,
            "jobCode": resolved_jc,
            "campaignName": camp_nm,
            "brandName": brand_nm or prev_entry.get("brandName") or "",
            "location": final_camp.get("location") or prev_entry.get("location") or "Chennai",
            "channel": final_camp.get("channel") or prev_entry.get("channel") or "Billboard",
            "status": final_camp.get("status") or prev_entry.get("status") or "Pending",
            "paid": bool(final_camp.get("paid", False)),
            "budget": final_camp.get("budget") or prev_entry.get("budget") or "",
            "start": final_camp.get("start") or prev_entry.get("start") or "",
            "end": final_camp.get("end") or prev_entry.get("end") or "",
            "assetIds": final_camp.get("assetIds") or prev_entry.get("assetIds") or [],
            "participants": final_camp.get("participants") or prev_entry.get("participants") or [],
            "notify": final_camp.get("notify") or prev_entry.get("notify") or "Email",
            "updatedAt": now_iso,
        }
        ordered_bw = {cid: board_entry}
        for k, v in merged_bw.items():
            if k != cid:
                ordered_bw[k] = v

        next_app = {
            **cur_app,
            "boardWorkflow": ordered_bw,
            "brandCreativesMap": cr_map,
            "iboxFeeds": ib_map,
        }
        if _is_real_creative_url(final_url):
            next_app["brandCreativeUrl"] = final_url

        write_tasks = [
            (f"taaraa_os/campaigns/{cid}/campaign.json", final_camp),
            ("json_db/campaigns.json", camps),
            ("json_db/workspace.json", ws),
            ("records/workspace.json", ws),
            ("json_db/board_workflow.json", ordered_bw),
            ("json_db/app_state.json", next_app),
            ("records/app_state.json", next_app),
        ]
        if cr_map:
            write_tasks.append(("json_db/brand_creatives.json", cr_map))
        _parallel_write_json(write_tasks)

        try:
            append_workflow_event({
                "eventType": "CAMPAIGN_SAVED_SUPABASE",
                "campaignId": cid,
                "jobCode": resolved_jc,
                "brand": brand_nm,
                "details": {
                    "campaignName": camp_nm,
                    "status": final_camp.get("status") or "Pending",
                    "creativeUrl": final_url,
                    "storageKey": f"taaraa_os/campaigns/{cid}/campaign.json",
                },
            })
        except Exception:
            pass

        return {
            "success": True,
            "persisted": True,
            "campaign": final_camp,
            "boardWorkflowEntry": board_entry,
            "creativeUrl": final_url,
            "creativeIsSupabase": final_is_sb,
            "storageKey": f"taaraa_os/campaigns/{cid}/campaign.json",
            "totalCampaigns": len(camps),
            "boardWorkflowCount": len(ordered_bw),
        }


def load_pipelines(force_refresh: bool = False) -> dict:
    fetched = _parallel_read_json(
        {"rec_p": ("records/pipelines.json", {}), "jdb_p": ("json_db/pipelines.json", {})},
        force_refresh=force_refresh,
    )
    rec_p = fetched["rec_p"]
    jdb_p = fetched["jdb_p"]
    out = {}
    if isinstance(jdb_p, dict):
        out.update(jdb_p)
    if isinstance(rec_p, dict):
        out.update(rec_p)
    return out


def save_pipeline_doc(campaign_id: str, doc_to_save: dict) -> dict:
    with _LOCK:
        pipelines = load_pipelines(force_refresh=True)
        pipelines[campaign_id] = doc_to_save
        write_json_record("pipelines.json", pipelines)
        write_bucket_json("json_db/pipelines.json", pipelines)
    return doc_to_save


def load_stakeholder(role: str, force_refresh: bool = False) -> dict:
    safe_role = normalize_role(role)
    if not safe_role:
        return {}
    fetched = _parallel_read_json(
        {
            "rec_doc": (f"records/stakeholders/{safe_role}.json", {}),
            "jdb_jobs": (f"json_db/stakeholders/{safe_role}/jobs.json", {}),
            "jdb_prof": (f"json_db/stakeholders/{safe_role}/profile.json", {}),
        },
        force_refresh=force_refresh,
    )
    rec_doc = fetched["rec_doc"]
    jdb_jobs = fetched["jdb_jobs"]
    jdb_prof = fetched["jdb_prof"]

    out = rec_doc if isinstance(rec_doc, dict) else {}
    if isinstance(jdb_prof, dict) and jdb_prof and not out.get("profile"):
        out["profile"] = jdb_prof
    rec_jobs = _as_dict(out.get("jobs"))
    if isinstance(jdb_jobs, dict) and jdb_jobs:
        if not rec_jobs:
            out["jobs"] = jdb_jobs
        else:
            # Merge completedJobs and proof maps cleanly so Board completions appear in Main Site too
            comp_list = list(rec_jobs.get("completedJobs") or [])
            seen_comp = {str(c.get("id")) for c in comp_list if isinstance(c, dict) and c.get("id")}
            for c in (jdb_jobs.get("completedJobs") or []):
                if isinstance(c, dict) and c.get("id") and str(c["id"]) not in seen_comp:
                    comp_list.append(c)
                    seen_comp.add(str(c["id"]))
            out["jobs"] = {
                **jdb_jobs,
                **rec_jobs,
                "completedJobs": comp_list[:35],
                "acceptedAgencyJobIds": {**_as_dict(jdb_jobs.get("acceptedAgencyJobIds")), **_as_dict(rec_jobs.get("acceptedAgencyJobIds"))},
                "completedAgencyJobIds": {**_as_dict(jdb_jobs.get("completedAgencyJobIds")), **_as_dict(rec_jobs.get("completedAgencyJobIds"))},
                "jobCompletionProofs": {**_as_dict(jdb_jobs.get("jobCompletionProofs")), **_as_dict(rec_jobs.get("jobCompletionProofs"))},
                "jobInstallerProofs": {**_as_dict(jdb_jobs.get("jobInstallerProofs")), **_as_dict(rec_jobs.get("jobInstallerProofs"))},
                "indCompletionProofs": {**_as_dict(jdb_jobs.get("indCompletionProofs")), **_as_dict(rec_jobs.get("indCompletionProofs"))},
                "indInstallerProofs": {**_as_dict(jdb_jobs.get("indInstallerProofs")), **_as_dict(rec_jobs.get("indInstallerProofs"))},
                "customBillboardPhotos": {**_as_dict(jdb_jobs.get("customBillboardPhotos")), **_as_dict(rec_jobs.get("customBillboardPhotos"))},
                "customBillboardSpecs": {**_as_dict(jdb_jobs.get("customBillboardSpecs")), **_as_dict(rec_jobs.get("customBillboardSpecs"))},
                "readNotifIds": list(dict.fromkeys(list(jdb_jobs.get("readNotifIds") or []) + list(rec_jobs.get("readNotifIds") or []))),
                "walletTransactions": (rec_jobs.get("walletTransactions") or jdb_jobs.get("walletTransactions") or [])[:100],
                "issueReports": (rec_jobs.get("issueReports") or jdb_jobs.get("issueReports") or [])[:100],
            }
    if out:
        out.setdefault("role", safe_role)
    return out


def save_stakeholder(role: str, body: dict) -> dict:
    safe_role = normalize_role(role)
    if not safe_role:
        raise ValueError("Invalid stakeholder role")
    with _LOCK:
        cur = load_stakeholder(safe_role, force_refresh=True)
        if "profile" in body and isinstance(body["profile"], dict):
            existing_prof = _as_dict(cur.get("profile"))
            cur["profile"] = {**existing_prof, **{k: v for k, v in body["profile"].items() if k != "_id"}}
            write_bucket_json(f"json_db/stakeholders/{safe_role}/profile.json", cur["profile"])
        if "jobs" in body and isinstance(body["jobs"], dict):
            jobs_in = body["jobs"]
            existing_jobs = _as_dict(cur.get("jobs"))
            merged_jobs = dict(existing_jobs)
            merged_jobs["role"] = safe_role
            if "completedJobs" in jobs_in and isinstance(jobs_in["completedJobs"], list):
                merged_jobs["completedJobs"] = jobs_in["completedJobs"][:35]
            elif "completedJobs" not in merged_jobs:
                merged_jobs["completedJobs"] = []
            for dict_key in (
                "completedAgencyJobIds",
                "acceptedAgencyJobIds",
                "customBillboardPhotos",
                "customBillboardSpecs",
                "jobCompletionProofs",
                "jobInstallerProofs",
                "indCompletionProofs",
                "indInstallerProofs",
                "proofRunnerState",
            ):
                if dict_key in jobs_in and isinstance(jobs_in[dict_key], dict):
                    merged_jobs[dict_key] = jobs_in[dict_key]
                else:
                    merged_jobs.setdefault(dict_key, {})
            if "individualJobs" in jobs_in and isinstance(jobs_in["individualJobs"], list):
                merged_jobs["individualJobs"] = jobs_in["individualJobs"]
            else:
                merged_jobs.setdefault("individualJobs", [])
            if "readNotifIds" in jobs_in and isinstance(jobs_in["readNotifIds"], list):
                merged_jobs["readNotifIds"] = jobs_in["readNotifIds"][-200:]
            else:
                merged_jobs.setdefault("readNotifIds", [])
            if "availableForVisits" in jobs_in:
                merged_jobs["availableForVisits"] = bool(jobs_in["availableForVisits"])
            if "walletTransactions" in jobs_in and isinstance(jobs_in["walletTransactions"], list):
                merged_jobs["walletTransactions"] = jobs_in["walletTransactions"][:100]
            else:
                merged_jobs.setdefault("walletTransactions", [])
            if "issueReports" in jobs_in and isinstance(jobs_in["issueReports"], list):
                merged_jobs["issueReports"] = jobs_in["issueReports"][:100]
            else:
                merged_jobs.setdefault("issueReports", [])
            cur["jobs"] = merged_jobs
            write_bucket_json(f"json_db/stakeholders/{safe_role}/jobs.json", cur["jobs"])
        cur["role"] = safe_role
        cur["updatedAt"] = datetime.now(timezone.utc).isoformat()
        write_json_record(f"stakeholders/{safe_role}.json", cur)
        prof_for_pg = _as_dict(cur.get("profile"))
        _mirror_to_postgres("taaraa_stakeholders", {
            "role": safe_role,
            "business_name": prof_for_pg.get("businessName") or "",
            "nizam_id": prof_for_pg.get("nizamId") or "",
            "wallet_balance": float(prof_for_pg.get("walletBalance") or 0),
            "profile_json": prof_for_pg,
            "jobs_json": cur.get("jobs") or {},
            "updated_at": cur["updatedAt"],
        }, on_conflict="role")
        return cur


def load_board_signals(force_refresh: bool = False) -> dict:
    fetched = _parallel_read_json(
        {
            "rec_sig": ("records/board_signals.json", {}),
            "jdb_sig": ("json_db/board_signals.json", {}),
        },
        force_refresh=force_refresh,
    )
    rs = fetched["rec_sig"] if isinstance(fetched["rec_sig"], dict) else {}
    js = fetched["jdb_sig"] if isinstance(fetched["jdb_sig"], dict) else {}

    by_role = {}
    if isinstance(rs.get("byRole"), dict):
        by_role.update(rs["byRole"])
    if isinstance(js.get("byRole"), dict):
        by_role.update(js["byRole"])

    missing_roles = [r for r in VALID_ROLES if r not in by_role]
    if missing_roles:
        role_sigs = _parallel_read_json(
            {r: (f"json_db/stakeholders/{r}/signal.json", None) for r in missing_roles},
            force_refresh=force_refresh,
        )
        for r in missing_roles:
            role_sig = role_sigs.get(r)
            if isinstance(role_sig, dict) and (role_sig.get("space1Image") or role_sig.get("image")):
                by_role[r] = role_sig

    all_doc = _as_dict(rs.get("all"))
    if not all_doc and by_role:
        all_doc = {
            "boardId": js.get("boardId") or "ST-BOARD-CH01",
            "lastUpdated": js.get("lastUpdated") or rs.get("updatedAt"),
            "byRole": by_role,
        }
    return {
        "all": all_doc,
        "byRole": by_role,
        "updatedAt": js.get("lastUpdated") or rs.get("updatedAt"),
    }


def save_board_signals(role: str | None, payload: dict | None, all_signals: dict | None) -> dict:
    with _LOCK:
        cur = load_board_signals(force_refresh=True)
        by_role = dict(cur.get("byRole") or {})
        updated_roles = set()
        if role and role != "all" and isinstance(payload, dict):
            by_role[role] = payload
            updated_roles.add(role)
        if isinstance(all_signals, dict):
            cur["all"] = all_signals
            all_by_role = _as_dict(all_signals.get("byRole"))
            if all_by_role:
                for rk in VALID_ROLES:
                    rp = all_by_role.get(rk)
                    if isinstance(rp, dict):
                        by_role[rk] = rp
                        updated_roles.add(rk)
        now_iso = datetime.now(timezone.utc).isoformat()
        rec_doc = {"all": cur.get("all") or {}, "byRole": by_role, "updatedAt": now_iso}
        jdb_doc = {
            "boardId": (cur.get("all") or {}).get("boardId") or "ST-BOARD-CH01",
            "lastUpdated": now_iso,
            "byRole": by_role,
        }
        write_json_record("board_signals.json", rec_doc)
        write_bucket_json("json_db/board_signals.json", jdb_doc)
        for rk in updated_roles:
            norm_rk = normalize_role(rk)
            if norm_rk and isinstance(by_role.get(rk), dict):
                write_bucket_json(f"json_db/stakeholders/{norm_rk}/signal.json", by_role[rk])
        return rec_doc


def load_app_state(force_refresh: bool = False) -> dict:
    fetched = _parallel_read_json(
        {
            "rec_app": ("records/app_state.json", {}),
            "jdb_app": ("json_db/app_state.json", {}),
            "jdb_bw": ("json_db/board_workflow.json", {}),
            "jdb_creatives": ("json_db/brand_creatives.json", {}),
        },
        force_refresh=force_refresh,
    )
    rec_app = fetched["rec_app"]
    jdb_app = fetched["jdb_app"]
    jdb_bw = fetched["jdb_bw"]
    jdb_creatives = fetched["jdb_creatives"]

    merged: dict = {}
    if isinstance(jdb_app, dict):
        merged.update(jdb_app)
    if isinstance(rec_app, dict):
        merged.update(rec_app)

    bw = merge_board_workflow_maps(
        jdb_bw if isinstance(jdb_bw, dict) else {},
        (jdb_app.get("boardWorkflow") if isinstance(jdb_app, dict) else {}),
    )
    if isinstance(rec_app, dict) and isinstance(rec_app.get("boardWorkflow"), dict):
        bw = merge_board_workflow_maps(bw, rec_app["boardWorkflow"])
    if bw:
        merged["boardWorkflow"] = bw

    if isinstance(jdb_creatives, dict) and jdb_creatives:
        cur_creatives = _as_dict(merged.get("brandCreativesMap"))
        merged["brandCreativesMap"] = {**jdb_creatives, **cur_creatives}

    return merged


def update_app_state_kv(items: dict) -> dict:
    with _LOCK:
        cur = load_app_state(force_refresh=True)
        for k, v in (items or {}).items():
            if not k:
                continue
            sk = str(k)
            if sk == "boardWorkflow" and isinstance(v, dict):
                merged_bw = merge_board_workflow_maps(cur.get("boardWorkflow"), v)
                cur["boardWorkflow"] = merged_bw
                write_bucket_json("json_db/board_workflow.json", merged_bw)
            elif sk == "brandCreativesMap" and isinstance(v, dict):
                merged_creatives = {**_as_dict(cur.get("brandCreativesMap")), **v}
                cur["brandCreativesMap"] = merged_creatives
                write_bucket_json("json_db/brand_creatives.json", merged_creatives)
            else:
                cur[sk] = v
        write_json_record("app_state.json", cur)
        write_bucket_json("json_db/app_state.json", cur)
        bw_in = (items or {}).get("boardWorkflow")
        if isinstance(bw_in, dict):
            for bw_cid, bw_entry in bw_in.items():
                if not isinstance(bw_entry, dict):
                    continue
                st_map = _as_dict(bw_entry.get("steps"))
                pr_done = str((st_map.get("proof-runner") or {}).get("status") or "").lower() == "completed"
                ins_done = str((st_map.get("installer") or {}).get("status") or "").lower() == "completed"
                if pr_done or ins_done:
                    try:
                        sync_completed_campaign_to_ibox(bw_cid, cur.get("boardWorkflow", {}).get(bw_cid), day=1)
                    except Exception:
                        pass
        return cur


def save_campaign_creative_record(
    campaign_id: str,
    image_url: str,
    file_name: str,
    object_key: str = "",
    brand_name: str = "",
    campaign_name: str = "",
    job_code: str = "",
    is_supabase: bool = True,
    file_size: str = "",
) -> dict:
    """Atomically save a campaign's uploaded creative across Workspace, Campaigns, Board Workflow, Brand Creatives & Pipelines."""
    cid = (campaign_id or "").strip()
    if not cid:
        raise ValueError("campaign_id is required")
    now_iso = datetime.now(timezone.utc).isoformat()
    safe_file = (file_name or "Ad Creative").strip() or "Ad Creative"
    is_sb = bool(is_supabase or is_supabase_url(image_url))

    with _LOCK:
        # 1. Update Workspace & Campaigns
        ws = load_workspace(force_refresh=True)
        camps = list(ws.get("campaigns") or [])
        matched = None
        for idx, c in enumerate(camps):
            if isinstance(c, dict) and str(c.get("id")) == cid:
                matched = {**c}
                camps[idx] = matched
                break

        resolved_brand = (brand_name or (matched.get("brand") if matched else "") or "").strip()
        resolved_cname = (campaign_name or (matched.get("name") if matched else "") or cid).strip()
        resolved_jc = (
            job_code
            or (matched.get("jobCode") if matched else "")
            or (f"JOB-{cid[4:]}" if cid.startswith("CMP-") else f"JOB-{cid}")
        ).strip()

        creative_patch = {
            "creative": safe_file,
            "creativeUrl": image_url,
            "creativeObjectKey": object_key or "",
            "creativeUploadedAt": now_iso,
            "creativeIsSupabase": is_sb,
        }
        if matched is not None:
            matched.update(creative_patch)
            if resolved_brand and not matched.get("brand"):
                matched["brand"] = resolved_brand
            if resolved_cname and not matched.get("name"):
                matched["name"] = resolved_cname
            if resolved_jc and not matched.get("jobCode"):
                matched["jobCode"] = resolved_jc
        elif campaign_name or brand_name:
            ag = _as_dict(ws.get("agency"))
            matched = {
                "id": cid,
                "jobCode": resolved_jc,
                "name": resolved_cname,
                "brand": resolved_brand,
                "location": "Chennai",
                "channel": "Billboard",
                "agencyName": ag.get("name") or "Kraft Media Solutions",
                "agencyCode": ag.get("code") or "AGY-4827-1936",
                "status": "Pending",
                "paid": False,
                "createdAt": now_iso,
                **creative_patch,
            }
            camps.insert(0, matched)

        ws["campaigns"] = camps
        ws["lastUpdated"] = now_iso
        write_json_record("workspace.json", ws)
        write_bucket_json("json_db/workspace.json", ws)
        write_bucket_json("json_db/campaigns.json", camps)

        # 2. Update Brand Creatives Map
        jdb_cr = read_bucket_json("json_db/brand_creatives.json", default={}, force_refresh=True)
        cr_map = dict(jdb_cr) if isinstance(jdb_cr, dict) else {}
        brand_creative_entry = {
            "campaignId": cid,
            "jobCode": resolved_jc,
            "brandName": resolved_brand,
            "campaignName": resolved_cname,
            "fileName": safe_file,
            "imageUrl": image_url,
            "supabaseUrl": image_url if is_sb else "",
            "objectKey": object_key or "",
            "isSupabase": is_sb,
            "uploadedAt": now_iso,
        }
        cr_map[f"id:{cid}"] = brand_creative_entry
        norm_b = re.sub(r"\s+", " ", resolved_brand.lower()).strip()
        if norm_b:
            cr_map[f"brand:{norm_b}"] = brand_creative_entry
        norm_c = re.sub(r"\s+", " ", resolved_cname.lower()).strip()
        if norm_c:
            cr_map[f"campaign:{norm_c}"] = brand_creative_entry
        write_bucket_json("json_db/brand_creatives.json", cr_map)

        # 3. Update Board Workflow (json_db/board_workflow.json + app_state mirror)
        cur_jbw = read_bucket_json("json_db/board_workflow.json", default={}, force_refresh=True)
        cur_app = _as_dict(load_app_state(force_refresh=True))
        bw_map = merge_board_workflow_maps(
            _as_dict(cur_jbw),
            _as_dict(cur_app.get("boardWorkflow")),
        )
        bw_map = ensure_workflow_entries_for_campaigns(bw_map, camps, ws.get("agency"), brand_creatives_map=cr_map)
        prev_bw = _as_dict(bw_map.get(cid))
        ag = _as_dict(ws.get("agency"))
        board_entry = {
            **prev_bw,
            "campaignId": cid,
            "jobCode": resolved_jc,
            "campaignName": resolved_cname,
            "brandName": resolved_brand or prev_bw.get("brandName") or "",
            "location": prev_bw.get("location") or (matched.get("location") if matched else "") or "Chennai",
            "agencyName": prev_bw.get("agencyName") or ag.get("name") or "Kraft Media Solutions",
            "agencyCode": prev_bw.get("agencyCode") or ag.get("code") or "AGY-4827-1936",
            "creative": safe_file,
            "creativeName": safe_file,
            "creativeUrl": image_url,
            "brandCreativeUrl": image_url,
            "creativeObjectKey": object_key or "",
            "creativeUploadedAt": now_iso,
            "creativeIsSupabase": is_sb,
            "steps": prev_bw.get("steps") or _build_empty_board_steps(),
            "createdAt": prev_bw.get("createdAt") or now_iso,
            "updatedAt": now_iso,
        }
        bw_map[cid] = board_entry
        write_bucket_json("json_db/board_workflow.json", bw_map)

        merged_app = {
            **cur_app,
            "boardWorkflow": bw_map,
            "brandCreativesMap": {
                **_as_dict(cur_app.get("brandCreativesMap")),
                **cr_map,
            },
            "brandCreativeUrl": image_url,
        }
        write_json_record("app_state.json", merged_app)
        write_bucket_json("json_db/app_state.json", merged_app)

        # 4. Update Pipeline for this campaignId
        pipelines = load_pipelines(force_refresh=True)
        prev_pipe = _as_dict(pipelines.get(cid))
        prev_cr = _as_dict(prev_pipe.get("creative"))
        next_pipe = {
            **prev_pipe,
            "campaignId": cid,
            "jobCode": resolved_jc,
            "brand": resolved_brand or prev_pipe.get("brand") or "",
            "campaignName": resolved_cname,
            "creative": {
                **prev_cr,
                "fileName": safe_file,
                "imageUrl": image_url,
                "supabaseUrl": image_url if is_sb else prev_cr.get("supabaseUrl", ""),
                "objectKey": object_key or "",
                "isSupabase": is_sb,
                "uploadedAt": now_iso,
                "boardId": prev_cr.get("boardId") or "ST-BOARD-CH01",
                **({"fileSize": file_size} if file_size else {}),
            },
            "lastUpdated": now_iso,
        }
        pipelines[cid] = next_pipe
        write_json_record("pipelines.json", pipelines)
        write_bucket_json("json_db/pipelines.json", pipelines)

        # 5. Append Workflow Event
        try:
            append_workflow_event({
                "eventType": "BRAND_CREATIVE_UPLOADED",
                "campaignId": cid,
                "jobCode": resolved_jc,
                "brand": resolved_brand,
                "details": {
                    "campaignName": resolved_cname,
                    "fileName": safe_file,
                    "imageUrl": image_url,
                    "objectKey": object_key or "",
                    "isSupabase": is_sb,
                },
            })
        except Exception:
            pass

        return {
            "campaignId": cid,
            "jobCode": resolved_jc,
            "fileName": safe_file,
            "imageUrl": image_url,
            "objectKey": object_key or "",
            "isSupabase": is_sb,
            "uploadedAt": now_iso,
            "boardWorkflowEntry": board_entry,
            "brandCreativeEntry": brand_creative_entry,
        }


def resolve_campaign_creative_url(
    campaign_id: str = "",
    brand_name: str = "",
    campaign_name: str = "",
) -> str:
    """Resolve the uploaded brand/campaign creative URL from Workspace, Brand Creatives, Board Workflow, Bucket & Pipelines."""
    cid = (campaign_id or "").strip()
    nb = re.sub(r"\s+", " ", (brand_name or "").strip().lower())
    nc = re.sub(r"\s+", " ", (campaign_name or "").strip().lower())
    candidates: list[Any] = []

    try:
        ws = load_workspace(force_refresh=False)
        camps = ws.get("campaigns") or []
    except Exception:
        camps = []

    try:
        cr_map = read_bucket_json("json_db/brand_creatives.json", default={}, force_refresh=False)
        if not isinstance(cr_map, dict):
            cr_map = {}
    except Exception:
        cr_map = {}

    try:
        bw_map = read_bucket_json("json_db/board_workflow.json", default={}, force_refresh=False)
        if not isinstance(bw_map, dict):
            bw_map = {}
    except Exception:
        bw_map = {}

    # 1. Exact campaignId match in workspace.campaigns (from Create Campaign or Brand Review)
    if cid:
        for c in camps:
            if isinstance(c, dict) and str(c.get("id")) == cid and _is_real_creative_url(c.get("creativeUrl")):
                candidates.append(c["creativeUrl"])
        # 2. json_db/brand_creatives.json['id:<cid>']
        ce = cr_map.get(f"id:{cid}")
        if isinstance(ce, dict):
            candidates.extend([ce.get("supabaseUrl"), ce.get("imageUrl")])
        # 3. json_db/board_workflow.json[cid]
        be = bw_map.get(cid)
        if isinstance(be, dict):
            candidates.extend([be.get("creativeUrl"), be.get("brandCreativeUrl")])
        # 4. compact_bucket_index()['byCampaignCreative'][cid]
        try:
            bidx = compact_bucket_index(force_refresh=False)
            bc_url = (bidx.get("byCampaignCreative") or {}).get(cid)
            if _is_real_creative_url(bc_url):
                candidates.append(bc_url)
        except Exception:
            pass

    win = _pick_winning_creative_url(*candidates)
    if win:
        return win

    # 5. Matching brand_name or campaign_name in workspace.campaigns & brand_creatives.json
    fallback_candidates: list[Any] = []
    if nb or nc:
        for c in camps:
            if not isinstance(c, dict) or not _is_real_creative_url(c.get("creativeUrl")):
                continue
            cb = re.sub(r"\s+", " ", str(c.get("brand") or "").strip().lower())
            cn = re.sub(r"\s+", " ", str(c.get("name") or "").strip().lower())
            if (nb and cb == nb) or (nc and cn == nc):
                fallback_candidates.append(c["creativeUrl"])
        if nb:
            cr_b = _as_dict(cr_map.get(f"brand:{nb}"))
            if cr_b:
                fallback_candidates.extend([cr_b.get("supabaseUrl"), cr_b.get("imageUrl")])
        if nc:
            cr_c = _as_dict(cr_map.get(f"campaign:{nc}"))
            if cr_c:
                fallback_candidates.extend([cr_c.get("supabaseUrl"), cr_c.get("imageUrl")])

    win_fb = _pick_winning_creative_url(*fallback_candidates)
    if win_fb:
        return win_fb

    # 6. load_pipelines()[cid]['creative']['imageUrl']
    if cid:
        try:
            pipes = load_pipelines(force_refresh=False)
            p_cr = (pipes.get(cid) or {}).get("creative") or {}
            p_url = _pick_winning_creative_url(p_cr.get("supabaseUrl"), p_cr.get("imageUrl"))
            if p_url:
                return p_url
        except Exception:
            pass

    return ""


def _recompute_ibox_summary(feed: dict) -> dict:
    out = copy.deepcopy(feed) if isinstance(feed, dict) else {}
    days_raw = _as_dict(out.get("days"))
    norm_days = {}
    for dk, dv in days_raw.items():
        if not isinstance(dv, dict):
            continue
        try:
            d_num = int(dv.get("day") or dk)
        except Exception:
            continue
        d_str = str(d_num)
        slots = dict(_as_dict(dv.get("slots")))
        d_clean = {
            "day": d_num,
            "iboxMorning": dv.get("iboxMorning") or slots.get("1") or "",
            "iboxEvening": dv.get("iboxEvening") or slots.get("2") or "",
            "proofRunnerMorning": dv.get("proofRunnerMorning") or slots.get("3") or "",
            "proofRunnerEvening": dv.get("proofRunnerEvening") or slots.get("4") or "",
            "slots": {
                "1": slots.get("1") or dv.get("iboxMorning") or "",
                "2": slots.get("2") or dv.get("iboxEvening") or "",
                "3": slots.get("3") or dv.get("proofRunnerMorning") or "",
                "4": slots.get("4") or dv.get("proofRunnerEvening") or "",
            },
            "updatedAt": dv.get("updatedAt") or out.get("updatedAt") or "",
        }
        norm_days[d_str] = d_clean

    out["days"] = norm_days
    out["totalDaysWithProofs"] = len(norm_days)
    if "1" in norm_days:
        out["day01"] = norm_days["1"]
    if norm_days:
        latest_num = max(int(k) for k in norm_days.keys())
        latest_day = norm_days[str(latest_num)]
        day1_or_latest = norm_days.get("1") or latest_day
        out["latestDay"] = latest_num
        out["latest"] = latest_day
        for sk in ("iboxMorning", "iboxEvening", "proofRunnerMorning", "proofRunnerEvening"):
            out[sk] = latest_day.get(sk) or day1_or_latest.get(sk) or out.get(sk) or ""
    else:
        out["latestDay"] = 0
        out["latest"] = {}
    return out


def load_ibox_feeds(force_refresh: bool = False) -> dict:
    fetched = _parallel_read_json(
        {"rec_ib": ("records/ibox_feeds.json", {}), "jdb_ib": ("json_db/ibox_feeds.json", {})},
        force_refresh=force_refresh,
    )
    rec_ib = fetched["rec_ib"]
    jdb_ib = fetched["jdb_ib"]
    feeds: dict = {}
    for src in (rec_ib, jdb_ib):
        if not isinstance(src, dict):
            continue
        for cid, entry in src.items():
            if not cid or not isinstance(entry, dict):
                continue
            prev = _as_dict(feeds.get(cid))
            prev_days = _as_dict(prev.get("days"))
            in_days = _as_dict(entry.get("days"))
            merged_days = copy.deepcopy(prev_days)
            for dk, dv in in_days.items():
                if not isinstance(dv, dict):
                    continue
                pd = _as_dict(merged_days.get(dk))
                ps = _as_dict(pd.get("slots"))
                ins = _as_dict(dv.get("slots"))
                merged_days[dk] = {
                    **pd,
                    **dv,
                    "slots": {**ps, **ins},
                }
            feeds[cid] = _recompute_ibox_summary({**prev, **entry, "campaignId": cid, "days": merged_days})

    # Backfill missing campaign dailyProofs from pipelines if not yet in ibox_feeds.json
    try:
        pipelines = load_pipelines(force_refresh=False)
        for cid, pipe in (pipelines or {}).items():
            if not cid or not isinstance(pipe, dict):
                continue
            dp = pipe.get("dailyProofs")
            if not isinstance(dp, dict):
                continue
            cur_entry = _as_dict(feeds.get(cid), {"campaignId": cid, "days": {}})
            cur_days = dict(cur_entry.get("days") or {})
            any_added = False
            for dp_key, dp_val in dp.items():
                if not isinstance(dp_val, dict):
                    continue
                d_str = ""
                if dp_key == f"camp:{cid}":
                    d_str = "1"
                elif dp_key.startswith(f"camp:{cid}:d"):
                    d_str = dp_key.split(":d", 1)[1]
                elif str(dp_key).isdigit() and cid == "CMP-004":
                    d_str = str(int(dp_key))
                if not d_str or not d_str.isdigit():
                    continue
                existing_day: dict[str, Any] = _as_dict(cur_days.get(d_str), {"day": int(d_str), "slots": {}})
                slots = dict(existing_day.get("slots") or {})
                day_added = False
                for sn, sk in DAILY_SLOT_KEYS.items():
                    u = dp_val.get(sk)
                    if _is_real_creative_url(u) and not existing_day.get(sk):
                        existing_day[sk] = u
                        slots[str(sn)] = u
                        day_added = True
                if day_added:
                    any_added = True
                    existing_day["slots"] = slots
                    existing_day["updatedAt"] = dp_val.get("updatedAt") or existing_day.get("updatedAt") or ""
                    cur_days[d_str] = existing_day
            if any_added or (cid in feeds):
                cur_entry.setdefault("jobCode", pipe.get("jobCode") or f"JOB-{cid}")
                cur_entry.setdefault("brandName", pipe.get("brand") or "")
                cur_entry.setdefault("campaignName", pipe.get("campaignName") or cid)
                cur_entry["days"] = cur_days
                feeds[cid] = _recompute_ibox_summary(cur_entry)
    except Exception:
        pass
    return feeds


def save_campaign_daily_proof(
    campaign_id: str,
    day: int,
    slot_key: str,
    image_url: str,
    slot: int | None = None,
    object_key: str = "",
    job_code: str = "",
    brand_name: str = "",
    campaign_name: str = "",
    asset_code: str = "",
    location: str = "",
    is_supabase: bool = True,
) -> dict:
    """Persist day-by-day 4-angle campaign verification image across Supabase iBox, Board Workflow, Pipelines & Workspace."""
    cid = (campaign_id or "").strip() or "CMP-004"
    try:
        day_num = max(1, int(day or 1))
    except Exception:
        day_num = 1
    day_str = str(day_num)
    slot_num, resolved_slot_key = _normalize_daily_slot(slot=slot, slot_key=slot_key)
    now_iso = datetime.now(timezone.utc).isoformat()
    is_sb = bool(is_supabase or is_supabase_url(image_url))

    with _LOCK:
        # 1. Load workspace for campaign metadata
        ws = load_workspace(force_refresh=True)
        camps = list(ws.get("campaigns") or [])
        matched = None
        for c in camps:
            if isinstance(c, dict) and str(c.get("id")) == cid:
                matched = c
                break

        resolved_brand = (brand_name or (matched.get("brand") if matched else "") or "").strip()
        resolved_cname = (campaign_name or (matched.get("name") if matched else "") or cid).strip()
        resolved_jc = (
            job_code
            or (matched.get("jobCode") if matched else "")
            or (f"JOB-{cid[4:]}" if cid.startswith("CMP-") else f"JOB-{cid}")
        ).strip()
        resolved_asset = (
            asset_code
            or ((matched.get("assetIds") or [None])[0] if matched else None)
            or "CH17-02-001"
        )
        resolved_loc = (location or (matched.get("location") if matched else "") or "Chennai").strip()

        # 2. Update dedicated iBox Feeds (json_db/ibox_feeds.json & records/ibox_feeds.json)
        feeds = load_ibox_feeds(force_refresh=True)
        prev_feed = _as_dict(feeds.get(cid))
        days_map = copy.deepcopy(_as_dict(prev_feed.get("days")))
        prev_day = _as_dict(days_map.get(day_str), {"day": day_num, "slots": {}})
        day_slots = dict(_as_dict(prev_day.get("slots")))
        day_slots[str(slot_num)] = image_url
        updated_day = {
            **prev_day,
            "day": day_num,
            resolved_slot_key: image_url,
            "slots": day_slots,
            "isSupabase": is_sb,
            "updatedAt": now_iso,
        }
        if object_key:
            obj_keys = dict(_as_dict(prev_day.get("objectKeys")))
            obj_keys[resolved_slot_key] = object_key
            updated_day["objectKeys"] = obj_keys
        days_map[day_str] = updated_day

        ibox_entry = _recompute_ibox_summary({
            **prev_feed,
            "campaignId": cid,
            "jobCode": resolved_jc,
            "brandName": resolved_brand,
            "campaignName": resolved_cname,
            "assetCode": resolved_asset,
            "location": resolved_loc,
            "days": days_map,
            "updatedAt": now_iso,
        })
        feeds[cid] = ibox_entry
        write_json_record("ibox_feeds.json", feeds)
        write_bucket_json("json_db/ibox_feeds.json", feeds)

        # 3. Update Pipelines (records/pipelines.json & json_db/pipelines.json)
        pipelines = load_pipelines(force_refresh=True)
        prev_pipe = _as_dict(pipelines.get(cid))
        prev_dp = copy.deepcopy(_as_dict(prev_pipe.get("dailyProofs")))
        per_day_key = f"camp:{cid}:d{day_num}"
        day_pipe_obj = {
            **_as_dict(prev_dp.get(per_day_key)),
            resolved_slot_key: image_url,
            "updatedAt": now_iso,
        }
        prev_dp[per_day_key] = day_pipe_obj
        prev_dp[day_str] = day_pipe_obj
        master_key = f"camp:{cid}"
        if day_num == 1 or not isinstance(prev_dp.get(master_key), dict):
            prev_dp[master_key] = {
                **_as_dict(prev_dp.get(master_key)),
                resolved_slot_key: image_url,
                "updatedAt": now_iso,
            }
        prev_stages = copy.deepcopy(_as_dict(prev_pipe.get("stages")))
        if resolved_slot_key == "iboxMorning":
            comp_st = dict(_as_dict(prev_stages.get("completed")))
            comp_st["reached"] = True
            comp_st["finalBillboardPhoto"] = image_url
            comp_st["note"] = f"Completed proof saved from Day {day_num:02d} Morning Daylight View"
            prev_stages["completed"] = comp_st

        pipelines[cid] = {
            **prev_pipe,
            "campaignId": cid,
            "jobCode": resolved_jc,
            "brand": resolved_brand or prev_pipe.get("brand") or "",
            "campaignName": resolved_cname,
            "dailyProofs": prev_dp,
            "stages": prev_stages,
            "lastUpdated": now_iso,
        }
        write_json_record("pipelines.json", pipelines)
        write_bucket_json("json_db/pipelines.json", pipelines)

        # 4. Update Board Workflow & App State (json_db/board_workflow.json & app_state.json)
        cur_jbw = read_bucket_json("json_db/board_workflow.json", default={}, force_refresh=True)
        cur_app = _as_dict(load_app_state(force_refresh=True))
        jdb_cr = read_bucket_json("json_db/brand_creatives.json", default={}, force_refresh=True)
        bw_map = merge_board_workflow_maps(
            _as_dict(cur_jbw),
            _as_dict(cur_app.get("boardWorkflow")),
        )
        bw_map = ensure_workflow_entries_for_campaigns(
            bw_map,
            camps,
            ws.get("agency"),
            brand_creatives_map=jdb_cr if isinstance(jdb_cr, dict) else {},
            ibox_feeds_map=feeds,
        )
        prev_bw = _as_dict(bw_map.get(cid))
        ag = _as_dict(ws.get("agency"))
        board_entry = {
            **prev_bw,
            "campaignId": cid,
            "jobCode": resolved_jc,
            "campaignName": resolved_cname,
            "brandName": resolved_brand or prev_bw.get("brandName") or "",
            "location": resolved_loc,
            "agencyName": prev_bw.get("agencyName") or ag.get("name") or "Kraft Media Solutions",
            "agencyCode": prev_bw.get("agencyCode") or ag.get("code") or "AGY-4827-1936",
            "steps": prev_bw.get("steps") or _build_empty_board_steps(),
            "ibox": ibox_entry,
            "dailyProofs": days_map,
            "createdAt": prev_bw.get("createdAt") or now_iso,
            "updatedAt": now_iso,
        }
        bw_map[cid] = board_entry
        write_bucket_json("json_db/board_workflow.json", bw_map)

        merged_app = {
            **(cur_app if isinstance(cur_app, dict) else {}),
            "boardWorkflow": bw_map,
            "iboxFeeds": feeds,
        }
        write_json_record("app_state.json", merged_app)
        write_bucket_json("json_db/app_state.json", merged_app)

        # 5. Mirror compact iBox status onto matching campaign in Workspace / Campaigns
        if matched is not None:
            compact_ibox = {
                "latestDay": ibox_entry.get("latestDay", day_num),
                "totalDaysWithProofs": ibox_entry.get("totalDaysWithProofs", 1),
                "iboxMorning": ibox_entry.get("iboxMorning", ""),
                "iboxEvening": ibox_entry.get("iboxEvening", ""),
                "proofRunnerMorning": ibox_entry.get("proofRunnerMorning", ""),
                "proofRunnerEvening": ibox_entry.get("proofRunnerEvening", ""),
                "updatedAt": now_iso,
            }
            for idx, c in enumerate(camps):
                if isinstance(c, dict) and str(c.get("id")) == cid:
                    camps[idx] = {**c, "ibox": compact_ibox}
                    break
            ws["campaigns"] = camps
            ws["lastUpdated"] = now_iso
            write_json_record("workspace.json", ws)
            write_bucket_json("json_db/workspace.json", ws)
            write_bucket_json("json_db/campaigns.json", camps)

        # 6. Append Workflow Event
        try:
            append_workflow_event({
                "eventType": "DAILY_IBOX_PROOF_SAVED",
                "campaignId": cid,
                "jobCode": resolved_jc,
                "brand": resolved_brand,
                "details": {
                    "campaignName": resolved_cname,
                    "day": day_num,
                    "slot": slot_num,
                    "slotKey": resolved_slot_key,
                    "imageUrl": image_url,
                    "objectKey": object_key or "",
                    "isSupabase": is_sb,
                },
            })
        except Exception:
            pass

        return {
            "campaignId": cid,
            "jobCode": resolved_jc,
            "day": day_num,
            "slot": slot_num,
            "slotKey": resolved_slot_key,
            "imageUrl": image_url,
            "objectKey": object_key or "",
            "isSupabase": is_sb,
            "updatedAt": now_iso,
            "ibox": ibox_entry,
            "boardWorkflowEntry": board_entry,
        }


def _derive_ibox_slots_from_board_entry(entry: dict) -> dict:
    """Derive the 4 iBox Completed-module daily proof slots from completed workflow steps."""
    if not isinstance(entry, dict):
        return {}
    steps = _as_dict(entry.get("steps"))

    def _step_img(role_key: str, field: str) -> str:
        st = _as_dict(steps.get(role_key))
        u = st.get(field) or ""
        return u.strip() if _is_real_creative_url(u) else ""

    ins_s2 = _step_img("installer", "space2Image")
    ins_s1 = _step_img("installer", "space1Image")
    pr_s1 = _step_img("proof-runner", "space1Image")
    pr_s2 = _step_img("proof-runner", "space2Image")
    prn_s1 = _step_img("printer", "space1Image")
    fab_s1 = _step_img("fabricator", "space1Image")
    log_s2 = _step_img("logistics", "space2Image")
    creative = entry.get("creativeUrl") or entry.get("brandCreativeUrl") or ""
    if not _is_real_creative_url(creative):
        creative = ""

    ins_done = str((steps.get("installer") or {}).get("status") or "").lower() == "completed"
    pr_done = str((steps.get("proof-runner") or {}).get("status") or "").lower() == "completed"
    if not (ins_done or pr_done or pr_s1 or pr_s2 or ins_s2):
        return {}

    slots = {}
    slot1 = ins_s2 or pr_s2 or ins_s1 or creative
    slot2 = ins_s1 or log_s2 or prn_s1 or pr_s2 or fab_s1 or slot1
    slot3 = pr_s1 or (pr_s2 if pr_done else "") or (ins_s2 if pr_done else "")
    slot4 = pr_s2 or (pr_s1 if pr_done else "") or (ins_s1 if pr_done else "")

    if slot1 and (ins_done or pr_done):
        slots["iboxMorning"] = slot1
    if slot2 and (ins_done or pr_done):
        slots["iboxEvening"] = slot2
    if slot3 and pr_done:
        slots["proofRunnerMorning"] = slot3
    if slot4 and pr_done:
        slots["proofRunnerEvening"] = slot4
    return slots


def _apply_ibox_slots_to_state(
    cid: str,
    entry: dict,
    slots_to_write: dict,
    day: int,
    feeds: dict,
    pipelines: dict,
    bw_map: dict,
    camps: list,
    agency: dict,
    now_iso: str,
) -> dict:
    """In-memory batch update of all 5 Supabase collections for one campaign's 4 iBox slots."""
    day_str = str(max(1, int(day or 1)))
    day_num = int(day_str)
    matched = next((c for c in camps if isinstance(c, dict) and str(c.get("id")) == cid), None)
    resolved_brand = (entry.get("brandName") or (matched.get("brand") if matched else "") or "").strip()
    resolved_cname = (entry.get("campaignName") or (matched.get("name") if matched else "") or cid).strip()
    resolved_jc = (
        entry.get("jobCode")
        or (matched.get("jobCode") if matched else "")
        or (f"JOB-{cid[4:]}" if cid.startswith("CMP-") else f"JOB-{cid}")
    ).strip()
    resolved_asset = (
        entry.get("assetCode")
        or ((matched.get("assetIds") or [None])[0] if matched else None)
        or "CH17-02-001"
    )
    resolved_loc = (entry.get("location") or (matched.get("location") if matched else "") or "Chennai").strip()

    # 1. ibox_feeds
    prev_feed = _as_dict(feeds.get(cid))
    days_map = copy.deepcopy(_as_dict(prev_feed.get("days")))
    prev_day = _as_dict(days_map.get(day_str), {"day": day_num, "slots": {}})
    day_slots = dict(_as_dict(prev_day.get("slots")))
    updated_day = {**prev_day, "day": day_num, "isSupabase": True, "updatedAt": now_iso}
    for sk, img_u in slots_to_write.items():
        sn = DAILY_SLOT_NUMS[sk]
        updated_day[sk] = img_u
        day_slots[str(sn)] = img_u
    updated_day["slots"] = day_slots
    days_map[day_str] = updated_day

    ibox_entry = _recompute_ibox_summary({
        **prev_feed,
        "campaignId": cid,
        "jobCode": resolved_jc,
        "brandName": resolved_brand,
        "campaignName": resolved_cname,
        "assetCode": resolved_asset,
        "location": resolved_loc,
        "days": days_map,
        "updatedAt": now_iso,
    })
    feeds[cid] = ibox_entry

    # 2. pipelines
    prev_pipe = _as_dict(pipelines.get(cid))
    prev_dp = copy.deepcopy(_as_dict(prev_pipe.get("dailyProofs")))
    per_day_key = f"camp:{cid}:d{day_num}"
    day_pipe_obj = {
        **_as_dict(prev_dp.get(per_day_key)),
        **slots_to_write,
        "updatedAt": now_iso,
    }
    prev_dp[per_day_key] = day_pipe_obj
    prev_dp[day_str] = day_pipe_obj
    master_key = f"camp:{cid}"
    prev_dp[master_key] = {
        **_as_dict(prev_dp.get(master_key)),
        **slots_to_write,
        "updatedAt": now_iso,
    }
    prev_stages = copy.deepcopy(_as_dict(prev_pipe.get("stages")))
    if ibox_entry.get("iboxMorning"):
        comp_st = dict(_as_dict(prev_stages.get("completed")))
        comp_st["reached"] = True
        comp_st["finalBillboardPhoto"] = ibox_entry["iboxMorning"]
        comp_st["note"] = f"Completed proof synced from Day {day_num:02d} Morning Daylight View"
        prev_stages["completed"] = comp_st
    pipelines[cid] = {
        **prev_pipe,
        "campaignId": cid,
        "jobCode": resolved_jc,
        "brand": resolved_brand or prev_pipe.get("brand") or "",
        "campaignName": resolved_cname,
        "dailyProofs": prev_dp,
        "stages": prev_stages,
        "lastUpdated": now_iso,
    }

    # 3. board_workflow
    done_count, pct, active_role, camp_status = _compute_workflow_progress(entry)
    prev_bw = _as_dict(bw_map.get(cid), entry)
    bw_map[cid] = {
        **prev_bw,
        "campaignId": cid,
        "jobCode": resolved_jc,
        "campaignName": resolved_cname,
        "brandName": resolved_brand or prev_bw.get("brandName") or "",
        "location": resolved_loc,
        "agencyName": prev_bw.get("agencyName") or (agency or {}).get("name") or "Kraft Media Solutions",
        "agencyCode": prev_bw.get("agencyCode") or (agency or {}).get("code") or "AGY-4827-1936",
        "steps": prev_bw.get("steps") or _build_empty_board_steps(),
        "completedStepsCount": done_count,
        "progress": pct,
        "activeRole": active_role,
        "campaignStatus": camp_status,
        "ibox": ibox_entry,
        "dailyProofs": days_map,
        "createdAt": prev_bw.get("createdAt") or now_iso,
        "updatedAt": now_iso,
    }

    # 4. workspace / campaigns compact ibox mirror
    if matched is not None:
        compact_ibox = {
            "latestDay": ibox_entry.get("latestDay", day_num),
            "totalDaysWithProofs": ibox_entry.get("totalDaysWithProofs", 1),
            "iboxMorning": ibox_entry.get("iboxMorning", ""),
            "iboxEvening": ibox_entry.get("iboxEvening", ""),
            "proofRunnerMorning": ibox_entry.get("proofRunnerMorning", ""),
            "proofRunnerEvening": ibox_entry.get("proofRunnerEvening", ""),
            "updatedAt": now_iso,
        }
        for idx, c in enumerate(camps):
            if isinstance(c, dict) and str(c.get("id")) == cid:
                camps[idx] = {
                    **c,
                    "ibox": compact_ibox,
                    "progress": max(int(c.get("progress") or 0), pct),
                    "status": camp_status if pct >= 100 else (c.get("status") or camp_status),
                }
                break
    return ibox_entry


def sync_completed_campaign_to_ibox(campaign_id: str, board_entry: dict | None = None, day: int = 1) -> dict | None:
    """Atomically populate all 4 iBox Completed-module slots in one parallel batch write."""
    cid = (campaign_id or "").strip()
    if not cid:
        return None
    with _LOCK:
        ws = load_workspace(force_refresh=True)
        cur_app = load_app_state(force_refresh=True)
        feeds = load_ibox_feeds(force_refresh=True)
        pipelines = load_pipelines(force_refresh=True)
        bw_map = dict(cur_app.get("boardWorkflow") or {})
        entry = dict(board_entry if isinstance(board_entry, dict) else (bw_map.get(cid) or {}))
        if not entry:
            return None

        derived = _derive_ibox_slots_from_board_entry(entry)
        if not derived:
            return None

        existing_feed = _as_dict(feeds.get(cid))
        existing_days = _as_dict(existing_feed.get("days"))
        existing_day = _as_dict(existing_days.get(str(day)))

        slots_to_write = {}
        for sk in ("iboxMorning", "iboxEvening", "proofRunnerMorning", "proofRunnerEvening"):
            new_u = derived.get(sk)
            cur_u = existing_day.get(sk) or existing_feed.get(sk) or ""
            if new_u and not _is_real_creative_url(cur_u):
                slots_to_write[sk] = new_u
        if not slots_to_write:
            return existing_feed

        now_iso = datetime.now(timezone.utc).isoformat()
        camps = list(ws.get("campaigns") or [])
        ibox_entry = _apply_ibox_slots_to_state(
            cid, entry, slots_to_write, day, feeds, pipelines, bw_map, camps, ws.get("agency") or {}, now_iso
        )
        ws["campaigns"] = camps
        ws["lastUpdated"] = now_iso
        cur_app["boardWorkflow"] = bw_map
        cur_app["iboxFeeds"] = feeds
        _parallel_write_json([
            ("records/ibox_feeds.json", feeds),
            ("json_db/ibox_feeds.json", feeds),
            ("records/pipelines.json", pipelines),
            ("json_db/pipelines.json", pipelines),
            ("json_db/board_workflow.json", bw_map),
            ("records/app_state.json", cur_app),
            ("json_db/app_state.json", cur_app),
            ("records/workspace.json", ws),
            ("json_db/workspace.json", ws),
            ("json_db/campaigns.json", camps),
        ])
        return ibox_entry


def backfill_all_completed_ibox_feeds() -> dict:
    """Batch-sync every completed campaign's verified stakeholder proofs into the iBox Completed module in one fast pass."""
    with _LOCK:
        ws = load_workspace(force_refresh=True)
        cur_app = load_app_state(force_refresh=True)
        feeds = load_ibox_feeds(force_refresh=True)
        pipelines = load_pipelines(force_refresh=True)
        bw_map = dict(cur_app.get("boardWorkflow") or {})
        camps = list(ws.get("campaigns") or [])
        now_iso = datetime.now(timezone.utc).isoformat()
        synced_ids = []

        for cid, entry in list(bw_map.items()):
            if not isinstance(entry, dict):
                continue
            derived = _derive_ibox_slots_from_board_entry(entry)
            if not derived:
                continue
            existing_feed = _as_dict(feeds.get(cid))
            existing_days = _as_dict(existing_feed.get("days"))
            existing_day = _as_dict(existing_days.get("1"))
            slots_to_write = {}
            for sk in ("iboxMorning", "iboxEvening", "proofRunnerMorning", "proofRunnerEvening"):
                new_u = derived.get(sk)
                cur_u = existing_day.get(sk) or existing_feed.get(sk) or ""
                if new_u and not _is_real_creative_url(cur_u):
                    slots_to_write[sk] = new_u
            if not slots_to_write:
                continue
            _apply_ibox_slots_to_state(
                cid, entry, slots_to_write, 1, feeds, pipelines, bw_map, camps, ws.get("agency") or {}, now_iso
            )
            synced_ids.append(cid)

        if synced_ids:
            ws["campaigns"] = camps
            ws["lastUpdated"] = now_iso
            cur_app["boardWorkflow"] = bw_map
            cur_app["iboxFeeds"] = feeds
            _parallel_write_json([
                ("records/ibox_feeds.json", feeds),
                ("json_db/ibox_feeds.json", feeds),
                ("records/pipelines.json", pipelines),
                ("json_db/pipelines.json", pipelines),
                ("json_db/board_workflow.json", bw_map),
                ("records/app_state.json", cur_app),
                ("json_db/app_state.json", cur_app),
                ("records/workspace.json", ws),
                ("json_db/workspace.json", ws),
                ("json_db/campaigns.json", camps),
            ])
        return {"syncedCount": len(synced_ids), "campaignIds": synced_ids}


def load_proofs(force_refresh: bool = False) -> list:
    rec_rows = read_json_record("stakeholder_proofs.json", default=[], force_refresh=force_refresh)
    jdb_rows = read_bucket_json("json_db/stakeholder_proofs.json", default=[], force_refresh=force_refresh)
    combined = []
    seen = set()
    for p in (list(rec_rows or []) + list(jdb_rows or [])):
        if not isinstance(p, dict):
            continue
        sig = (str(p.get("role") or ""), str(p.get("slot") or ""), str(p.get("jobCode") or ""), str(p.get("imageUrl") or ""))
        if sig in seen:
            continue
        seen.add(sig)
        combined.append(p)
    combined.sort(key=lambda p: str(p.get("createdAt") or ""), reverse=True)
    return combined[:500]


def append_proof(doc: dict) -> str:
    with _LOCK:
        jdb_proofs = read_bucket_json("json_db/stakeholder_proofs.json", default=[], force_refresh=True)
        if not isinstance(jdb_proofs, list):
            jdb_proofs = []
        rec_proofs = read_json_record("stakeholder_proofs.json", default=[], force_refresh=True)
        if not isinstance(rec_proofs, list):
            rec_proofs = []

        new_id = f"prf_{int(time.time() * 1000)}_{len(jdb_proofs) + 1}"
        item = {k: v for k, v in (doc or {}).items() if k != "_id"}
        item["id"] = new_id
        img_url = item.get("imageUrl") or ""
        is_sb = bool(item.get("isSupabase") or item.get("isR2") or is_supabase_url(img_url))
        item["isSupabase"] = is_sb
        item["isR2"] = is_sb
        if is_sb and img_url:
            item["supabaseUrl"] = img_url
            item["r2Url"] = img_url
        item["createdAt"] = datetime.now(timezone.utc).isoformat()

        jdb_proofs.insert(0, item)
        rec_proofs.insert(0, item)
        write_bucket_json("json_db/stakeholder_proofs.json", jdb_proofs[:500])
        write_json_record("stakeholder_proofs.json", rec_proofs[:500])
        _mirror_to_postgres("taaraa_proofs", {
            "id": new_id,
            "role": normalize_role(item.get("role") or "") or str(item.get("role") or ""),
            "slot": _safe_int(item.get("slot"), 1),
            "campaign_id": str(item.get("campaignId") or ""),
            "job_code": str(item.get("jobCode") or ""),
            "image_url": str(item.get("imageUrl") or ""),
            "is_supabase": bool(item.get("isSupabase")),
            "note": str(item.get("note") or ""),
            "created_at": item["createdAt"],
        }, on_conflict="id")

        norm_role = normalize_role(item.get("role") or "")
        if norm_role:
            role_proofs = read_bucket_json(f"json_db/stakeholders/{norm_role}/proofs.json", default=[], force_refresh=True)
            if not isinstance(role_proofs, list):
                role_proofs = []
            role_proofs.insert(0, item)
            write_bucket_json(f"json_db/stakeholders/{norm_role}/proofs.json", role_proofs[:200])
        return new_id


def build_proof_indexes(proofs: list) -> tuple[dict, dict]:
    supabase_proofs: dict = {}
    board_proofs: dict = {}
    sorted_rows = sorted(
        [p for p in (proofs or []) if isinstance(p, dict) and p.get("imageUrl")],
        key=lambda p: (bool(p.get("isSupabase") or is_supabase_url(p.get("imageUrl"))), str(p.get("createdAt") or "")),
        reverse=True,
    )
    for p in sorted_rows[:250]:
        raw_role = p.get("role") or ""
        norm_role = normalize_role(raw_role) or str(raw_role).strip().lower()
        slot_val = p.get("slot")
        if not norm_role or slot_val not in (1, 2, "1", "2"):
            continue
        slot_k = str(slot_val)
        pr_job_code = p.get("jobCode") or ""
        pr_url = p.get("imageUrl") or ""

        if bool(p.get("isSupabase") or is_supabase_url(pr_url)):
            sb_bucket = supabase_proofs.setdefault(norm_role, {"byJobCode": {}, "latest": {}})
            if slot_k not in sb_bucket["latest"]:
                sb_bucket["latest"][slot_k] = pr_url
            if pr_job_code:
                jc_sb = sb_bucket["byJobCode"].setdefault(pr_job_code, {})
                if slot_k not in jc_sb:
                    jc_sb[slot_k] = pr_url

        bp_bucket = board_proofs.setdefault(norm_role, {"byJobCode": {}, "byCampaignId": {}, "latest": {}})
        if slot_k not in bp_bucket["latest"]:
            bp_bucket["latest"][slot_k] = pr_url
        if pr_job_code:
            jc_bp = bp_bucket["byJobCode"].setdefault(pr_job_code, {})
            if slot_k not in jc_bp:
                jc_bp[slot_k] = pr_url
        cid = p.get("campaignId") or ""
        if not cid:
            m_url = re.search(r"/(CMP-[A-Za-z0-9_-]+)", pr_url)
            if m_url:
                cid = m_url.group(1)
            elif pr_job_code:
                if str(pr_job_code).upper().startswith("CMP-"):
                    cid = pr_job_code
                else:
                    m_jc = re.match(r"^JOB-(?:(?:PRN|FAB|LOG|INS|PRF)-)?(\d+)$", str(pr_job_code).strip(), re.IGNORECASE)
                    if m_jc:
                        cid = f"CMP-{m_jc.group(1)}"
        if cid:
            c_map = bp_bucket["byCampaignId"].setdefault(cid, {})
            if slot_k not in c_map:
                c_map[slot_k] = pr_url

    return supabase_proofs, board_proofs


def load_workflow_events(force_refresh: bool = False) -> list:
    rec_rows = read_json_record("workflow_events.json", default=[], force_refresh=force_refresh)
    jdb_rows = read_bucket_json("json_db/workflow_events.json", default=[], force_refresh=force_refresh)
    rows = list(rec_rows or [])
    seen_ids = {str(e.get("id")) for e in rows if isinstance(e, dict) and e.get("id")}
    for e in (jdb_rows or []):
        if isinstance(e, dict) and str(e.get("id") or "") not in seen_ids:
            rows.append(e)
    rows.sort(key=lambda e: str(e.get("createdAt") or ""), reverse=True)
    return rows[:500]


def append_workflow_event(doc: dict) -> str:
    with _LOCK:
        events = load_workflow_events(force_refresh=True)
        new_id = f"evt_{int(time.time() * 1000)}_{len(events) + 1}"
        raw_doc = doc or {}
        raw_details = raw_doc.get("details")
        item = {
            "id": new_id,
            "eventType": raw_doc.get("eventType") or raw_doc.get("type"),
            "role": raw_doc.get("role"),
            "campaignId": raw_doc.get("campaignId"),
            "jobCode": raw_doc.get("jobCode"),
            "brand": raw_doc.get("brand"),
            "details": raw_details if isinstance(raw_details, dict) else raw_doc,
            "createdAt": datetime.now(timezone.utc).isoformat(),
        }
        events.insert(0, item)
        trimmed = events[:500]
        write_json_record("workflow_events.json", trimmed)
        write_bucket_json("json_db/workflow_events.json", trimmed)
        _mirror_to_postgres("taaraa_workflow_events", {
            "id": new_id,
            "event_type": str(item.get("eventType") or "EVENT"),
            "role": item.get("role"),
            "campaign_id": item.get("campaignId"),
            "job_code": item.get("jobCode"),
            "brand": item.get("brand"),
            "details_json": item.get("details") or {},
            "created_at": item["createdAt"],
        }, on_conflict="id")
        return new_id


def sync_all_state(payload: dict | None = None) -> dict:
    """Persist & merge all Main Site state collections into both json_db/ and records/."""
    body = payload if isinstance(payload, dict) else {}
    counts: dict = {}
    with _LOCK:
        ws_in = body.get("workspace")
        if isinstance(ws_in, dict) and ws_in:
            ws, ws_counts = save_workspace_payload(ws_in)
            counts["workspace"] = ws_counts
        else:
            ws = load_workspace(force_refresh=True)
            ws, ws_counts = save_workspace_payload(ws)
            counts["workspace"] = ws_counts

        pipe_in = body.get("pipeline")
        if isinstance(pipe_in, dict) and pipe_in.get("campaignId"):
            save_pipeline_doc(pipe_in["campaignId"], pipe_in)
            counts["pipeline"] = pipe_in["campaignId"]

        app_updates = _as_dict(body.get("appState"))
        bw_in = body.get("boardWorkflow")
        if isinstance(bw_in, dict):
            app_updates["boardWorkflow"] = bw_in
        cr_in = body.get("brandCreativesMap")
        if isinstance(cr_in, dict):
            app_updates["brandCreativesMap"] = cr_in
        if app_updates:
            updated_app = update_app_state_kv(app_updates)
            counts["appStateKeys"] = len(updated_app)

        bs_in = body.get("boardSignals")
        if isinstance(bs_in, dict):
            save_board_signals(bs_in.get("role") or "all", bs_in.get("payload"), bs_in.get("allSignals") or bs_in.get("all"))
            counts["boardSignals"] = True

        st_in = _as_dict(body.get("stakeholders"))
        saved_roles = []
        for r, sdata in st_in.items():
            norm_r = normalize_role(r)
            if norm_r and isinstance(sdata, dict):
                save_stakeholder(norm_r, sdata)
                saved_roles.append(norm_r)
        if saved_roles:
            counts["stakeholders"] = saved_roles

        final_app = load_app_state(force_refresh=True)
        bw_count = len(final_app.get("boardWorkflow") or {})
        return {"counts": counts, "boardWorkflowCount": bw_count, "campaignsCount": len(ws.get("campaigns") or [])}


_LEGACY_SB_HOSTS = (
    "https://zqrlvfklzzwxcvntjzls.supabase.co",
    "https://fynpwypxwvehkglfjlll.supabase.co",
)
_SEED_CAMPAIGN_IDS = {"CMP-001", "CMP-002", "CMP-003", "CMP-004"}
_SYNTHETIC_CAMP_RE = re.compile(r"^CMP-(?:VERIFY|LOG|PRI|INS|FAB|PRO)-", re.IGNORECASE)


def _rewrite_legacy_sb_url(val):
    if not isinstance(val, str) or not val:
        return val
    out = val
    for old_host in _LEGACY_SB_HOSTS:
        if old_host in out:
            out = out.replace(old_host, SUPABASE_URL)
    return out


def _is_real_generated_campaign(c: dict) -> bool:
    if not isinstance(c, dict):
        return False
    cid = str(c.get("id") or "").strip()
    if not cid:
        return False
    if cid in _SEED_CAMPAIGN_IDS:
        return False
    if _SYNTHETIC_CAMP_RE.match(cid):
        return False
    brand = str(c.get("brand") or c.get("brandName") or "").strip()
    name = str(c.get("name") or c.get("campaignName") or "").strip()
    if brand.upper() == "VERIFY_BRAND":
        return False
    if not name or (name == cid and not brand):
        return False
    return True


def build_supabase_data_models(ws: dict, app_state: dict | None = None, ibox_feeds: dict | None = None) -> dict:
    """Resolve and join all real Supabase data models (Agency, Brands, Assets, Partners, Orders, Campaigns)."""
    ws_dict = ws if isinstance(ws, dict) else {}
    app_dict = app_state if isinstance(app_state, dict) else {}
    ibox_dict = ibox_feeds if isinstance(ibox_feeds, dict) else {}
    bw_map = _as_dict(app_dict.get("boardWorkflow"))
    cr_map = _as_dict(app_dict.get("brandCreativesMap"))

    agency_model = copy.deepcopy(_as_dict(ws_dict.get("agency")))

    assets_list = []
    assets_by_id = {}
    for a in (ws_dict.get("assets") or []):
        if not isinstance(a, dict) or not a.get("id"):
            continue
        item = copy.deepcopy(a)
        if item.get("image"):
            item["image"] = _rewrite_legacy_sb_url(item["image"])
        assets_list.append(item)
        assets_by_id[str(item["id"])] = item
        if item.get("code"):
            assets_by_id[str(item["code"])] = item

    brands_list = []
    brands_by_name = {}
    for b in (ws_dict.get("brands") or []):
        if not isinstance(b, dict) or not (b.get("name") or b.get("id")):
            continue
        item = copy.deepcopy(b)
        brands_list.append(item)
        if item.get("name"):
            brands_by_name[str(item["name"]).strip().lower()] = item

    partners_list = []
    partners_by_id = {}
    for p in (ws_dict.get("partners") or []):
        if not isinstance(p, dict) or not p.get("id"):
            continue
        item = copy.deepcopy(p)
        partners_list.append(item)
        partners_by_id[str(item["id"])] = item

    orders_list = [copy.deepcopy(o) for o in (ws_dict.get("orders") or []) if isinstance(o, dict)]

    raw_campaigns = [c for c in (ws_dict.get("campaigns") or []) if isinstance(c, dict) and c.get("id")]
    real_campaigns = [c for c in raw_campaigns if _is_real_generated_campaign(c)]
    selected_campaigns = real_campaigns if real_campaigns else [
        c for c in raw_campaigns if not _SYNTHETIC_CAMP_RE.match(str(c.get("id") or ""))
    ]

    enriched_campaigns = []
    for c in selected_campaigns:
        item = copy.deepcopy(c)
        cid = str(item["id"])
        bw_entry = _as_dict(bw_map.get(cid))
        cr_raw = cr_map.get(f"id:{cid}") or cr_map.get(cid)
        cr_entry = cr_raw if isinstance(cr_raw, dict) else {}

        # Rewrite any legacy Supabase URLs
        if item.get("creativeUrl"):
            item["creativeUrl"] = _rewrite_legacy_sb_url(item["creativeUrl"])
        elif bw_entry.get("creativeUrl") or bw_entry.get("brandCreativeUrl") or cr_entry.get("imageUrl"):
            item["creativeUrl"] = _rewrite_legacy_sb_url(
                bw_entry.get("creativeUrl") or bw_entry.get("brandCreativeUrl") or cr_entry.get("imageUrl")
            )

        # Join Asset data models
        matched_assets = []
        for aid in (item.get("assetIds") or []):
            am = assets_by_id.get(str(aid))
            if am:
                matched_assets.append(am)
        primary_asset = matched_assets[0] if matched_assets else (assets_list[0] if assets_list else None)
        if primary_asset:
            item["assetModel"] = primary_asset
            item.setdefault("assetCode", primary_asset.get("code") or primary_asset.get("id") or "")
            item.setdefault("assetName", primary_asset.get("name") or "")
            item.setdefault("assetArea", primary_asset.get("area") or "")
            item.setdefault("assetType", primary_asset.get("type") or item.get("channel") or "Billboard")
        item["assetModels"] = matched_assets

        # Join Brand data model
        b_key = str(item.get("brand") or bw_entry.get("brandName") or "").strip().lower()
        b_model = brands_by_name.get(b_key)
        if b_model:
            item["brandModel"] = b_model

        # Join Partner data models
        matched_partners = [partners_by_id[str(pid)] for pid in (item.get("participants") or []) if str(pid) in partners_by_id]
        item["partnerModels"] = matched_partners

        # Join Agency data model
        item["agencyModel"] = {
            **agency_model,
            **({"name": item["agencyName"]} if item.get("agencyName") else {}),
            **({"code": item["agencyCode"]} if item.get("agencyCode") else {}),
        }

        # Join Workflow & iBox data models
        if bw_entry:
            item["workflowModel"] = {
                "steps": bw_entry.get("steps") or {},
                "updatedAt": bw_entry.get("updatedAt") or "",
            }
        ibox_entry = ibox_dict.get(cid) or item.get("ibox")
        if isinstance(ibox_entry, dict):
            item["iboxModel"] = ibox_entry

        enriched_campaigns.append(item)

    enriched_campaigns.sort(
        key=lambda x: str(
            x.get("pushedToStakeholdersAt")
            or x.get("updatedAt")
            or x.get("createdAt")
            or x.get("start")
            or ""
        ),
        reverse=True,
    )

    return {
        "agency": agency_model,
        "brands": brands_list,
        "partners": partners_list,
        "assets": assets_list,
        "orders": orders_list,
        "campaigns": enriched_campaigns,
        "counts": {
            "campaigns": len(enriched_campaigns),
            "assets": len(assets_list),
            "brands": len(brands_list),
            "partners": len(partners_list),
            "orders": len(orders_list),
        },
    }


def load_full_db_state(campaign_id: str = "CMP-004") -> dict:
    try:
        with ThreadPoolExecutor(max_workers=5) as ex:
            f_ws = ex.submit(load_workspace, False)
            f_pipes = ex.submit(load_pipelines, False)
            f_app = ex.submit(load_app_state, False)
            f_sigs = ex.submit(load_board_signals, False)
            f_proofs = ex.submit(load_proofs, False)
            f_ibox = ex.submit(load_ibox_feeds, False)
            f_wtx = ex.submit(load_wallet_transactions, False)
            f_iss = ex.submit(load_issue_reports, False)
            f_roles = {r: ex.submit(load_stakeholder, r, False) for r in VALID_ROLES}

            ws = f_ws.result() or {}
            pipelines = f_pipes.result() or {}
            app_state = f_app.result() or {}
            board_sigs = f_sigs.result() or {}
            proofs = f_proofs.result() or []
            ibox_feeds = f_ibox.result() or {}
            # These are lists: "or {}" turned an empty list into a dict and the
            # [:100] slice below raised KeyError, failing the whole /api/db/state call.
            wallet_txs = list(f_wtx.result() or [])
            issue_reports = list(f_iss.result() or [])

            st_profiles: dict[str, Any] = {}
            st_jobs: dict[str, Any] = {}
            for r, fut in f_roles.items():
                try:
                    sdoc = fut.result() or {}
                    if isinstance(sdoc.get("profile"), dict) and sdoc["profile"]:
                        st_profiles[r] = sdoc["profile"]
                    if isinstance(sdoc.get("jobs"), dict) and sdoc["jobs"]:
                        st_jobs[r] = sdoc["jobs"]
                except Exception:
                    pass

        if "cart" in app_state and isinstance(app_state.get("cart"), dict):
            ws.setdefault("cart", app_state["cart"])

        data_models = build_supabase_data_models(ws, app_state=app_state, ibox_feeds=ibox_feeds)
        agency_accounts = _load_agency_accounts(force_refresh=False)
        stakeholder_users = load_stakeholder_users(force_refresh=False)
        qr_logs = _load_qr_activation_logs(force_refresh=False)
        try:
            _existing_reg = read_json_record("identity_registry.json", default={}, force_refresh=False)
        except Exception:
            _existing_reg = {}
        identity_registry = _tid.rebuild_identity_registry(
            agency_accounts=agency_accounts,
            workspace_agencies=ws.get("agencies") if isinstance(ws.get("agencies"), list) else [],
            stakeholder_users=stakeholder_users,
            campaigns=data_models["campaigns"],
            qr_logs=qr_logs,
            existing_registry=_existing_reg if isinstance(_existing_reg, dict) else {},
        )
        reg_camps = identity_registry.get("campaigns") if isinstance(identity_registry.get("campaigns"), dict) else {}
        enriched_campaigns = []
        for c in data_models["campaigns"]:
            if not isinstance(c, dict):
                continue
            cid_key = _tid.normalize_id(c.get("id") or c.get("campaignId") or "")
            rlink = reg_camps.get(cid_key) if cid_key else None
            if isinstance(rlink, dict):
                enriched_campaigns.append({
                    **c,
                    "agencyId": rlink.get("agencyId") or c.get("agencyId") or c.get("agencyCode") or "",
                    "agencyCode": rlink.get("agencyId") or c.get("agencyCode") or "",
                    "agencyName": rlink.get("agencyName") or c.get("agencyName") or "",
                    "agencyStakeholderId": rlink.get("agencyStakeholderId") or c.get("agencyStakeholderId") or "",
                    "stakeholderLinks": rlink.get("stakeholderLinks") or c.get("stakeholderLinks") or {},
                    "stakeholderIds": rlink.get("stakeholderIds") or c.get("stakeholderIds") or [],
                    "qrBinding": rlink.get("qrBinding") or c.get("qrBinding") or {},
                    "identityMatch": rlink.get("identityMatch") or c.get("identityMatch") or {},
                })
            else:
                enriched_campaigns.append(c)
        data_models["campaigns"] = enriched_campaigns
        ws["campaigns"] = enriched_campaigns
        ws["assets"] = data_models["assets"]
        ws["brands"] = data_models["brands"]
        ws["partners"] = data_models["partners"]
        ws["orders"] = data_models["orders"]

        has_workspace = bool(
            ws.get("agency")
            or ws.get("brands")
            or ws.get("campaigns")
            or ws.get("partners")
            or ws.get("assets")
            or ws.get("orders")
        )
        supabase_proofs, board_proofs = build_proof_indexes(proofs)

        return {
            "success": True,
            "hasWorkspace": has_workspace,
            "workspace": ws if has_workspace else {},
            "dataModels": data_models,
            "agencies": list((identity_registry.get("agencies") or {}).values()),
            "stakeholderUsers": [_sanitize_user_record(u) for u in stakeholder_users if isinstance(u, dict)],
            "qrActivationLogs": qr_logs[:40],
            "identityRegistry": identity_registry,
            "pipeline": pipelines.get(campaign_id),
            "stakeholderProfiles": st_profiles,
            "stakeholderJobs": st_jobs,
            "boardSignals": {
                "all": board_sigs.get("all") or {},
                "byRole": board_sigs.get("byRole") or {},
            },
            "supabaseProofs": supabase_proofs,
            "boardProofs": board_proofs,
            "iboxFeeds": ibox_feeds,
            "walletTransactions": wallet_txs[:100],
            "issueReports": issue_reports[:100],
            "supabaseBucket": compact_bucket_index(force_refresh=False),
            "supabaseAuth": get_supabase_auth_state(),
            "appState": app_state,
        }
    except Exception as err:
        import traceback
        traceback.print_exc()
        return {
            "success": False,
            "error": str(err),
            "errorType": type(err).__name__,
            "campaignId": campaign_id,
        }


# ---------------------------------------------------------------------------
# Supabase-Backed Stakeholder Users, Wallet Ledger & Issue Reports
# ---------------------------------------------------------------------------

DEFAULT_DEMO_ACCOUNTS: tuple[dict[str, str], ...] = ()


def _hash_password(password: str, salt: str | None = None) -> str:
    s = salt or secrets.token_hex(12)
    digest = hashlib.sha256(f"{s}:{password}".encode("utf-8")).hexdigest()
    return f"sha256${s}${digest}"


def _verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    if stored.startswith("sha256$"):
        parts = stored.split("$", 2)
        if len(parts) != 3:
            return False
        _, salt, expected = parts
        actual = hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()
        return hmac.compare_digest(actual, expected)
    return hmac.compare_digest(str(stored), str(password))


def _sanitize_user_record(u: dict) -> dict:
    return {k: v for k, v in (u or {}).items() if k not in ("password", "passwordHash", "_id")}


_REGISTERED_USERS_MEM: dict[str, dict] = {}
_BUNDLED_USERS_FILE = os.path.join(BASE_DIR, "data", "stakeholder_users.json")
_LOCAL_USERS_FILE = (
    os.path.join(LOCAL_DATA_DIR, "stakeholder_users.json")
    if _IS_SERVERLESS
    else _BUNDLED_USERS_FILE
)


def _read_local_users_file() -> list:
    for candidate in (_LOCAL_USERS_FILE, _BUNDLED_USERS_FILE):
        try:
            if candidate and os.path.isfile(candidate):
                with open(candidate, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
                if isinstance(data, list) and data:
                    return data
        except Exception:
            pass
    return []


def _write_local_users_file(rows: list) -> None:
    try:
        os.makedirs(os.path.dirname(_LOCAL_USERS_FILE), exist_ok=True)
        tmp = f"{_LOCAL_USERS_FILE}.tmp.{threading.get_ident()}"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(rows[:500], fh, ensure_ascii=False, indent=2)
        os.replace(tmp, _LOCAL_USERS_FILE)
    except Exception:
        pass


def load_stakeholder_users(force_refresh: bool = False) -> list:
    rec_rows = []
    jdb_rows = []
    try:
        rec_rows = read_json_record("stakeholder_users.json", default=[], force_refresh=force_refresh) or []
    except Exception:
        rec_rows = []
    try:
        jdb_rows = read_bucket_json("json_db/stakeholder_users.json", default=[], force_refresh=force_refresh) or []
    except Exception:
        jdb_rows = []
    local_doc_rows = _local_read_doc("records/stakeholder_users.json")
    if not isinstance(local_doc_rows, list):
        local_doc_rows = []
    local_file_rows = _read_local_users_file()
    by_email: dict[str, dict] = {}
    for row in (
        list(jdb_rows)
        + list(rec_rows)
        + list(local_doc_rows)
        + list(local_file_rows)
        + list(_REGISTERED_USERS_MEM.values())
    ):
        if isinstance(row, dict) and row.get("email"):
            em = str(row["email"]).strip().lower()
            by_email[em] = row
    return list(by_email.values())


def _normalize_stakeholder_id(raw_id: Any) -> str:
    return re.sub(r"\s+", "", str(raw_id or "").strip()).upper()


def is_stakeholder_id_taken(stakeholder_id: str, exclude_email: str = "") -> bool:
    norm_id = _normalize_stakeholder_id(stakeholder_id)
    if not norm_id:
        return False
    ex_em = (exclude_email or "").strip().lower()
    try:
        for u in load_stakeholder_users(force_refresh=True):
            if not isinstance(u, dict):
                continue
            u_em = str(u.get("email") or "").strip().lower()
            if ex_em and u_em == ex_em:
                continue
            existing_ids = {
                _normalize_stakeholder_id(u.get("stakeholderId")),
                _normalize_stakeholder_id(u.get("nizamId")),
            }
            if norm_id in existing_ids:
                return True
    except Exception:
        pass
    return False


def _load_agency_accounts(force_refresh: bool = False) -> list[dict[str, Any]]:
    try:
        rec = read_json_record("agency_accounts.json", default=[], force_refresh=force_refresh)
    except Exception:
        rec = []
    try:
        jdb = read_bucket_json("json_db/agency_accounts.json", default=[], force_refresh=force_refresh)
    except Exception:
        jdb = []
    by_email: dict[str, dict[str, Any]] = {}
    for arr in (jdb if isinstance(jdb, list) else [], rec if isinstance(rec, list) else []):
        for row in arr:
            if not isinstance(row, dict):
                continue
            em = str(row.get("email") or "").strip().lower() or str(row.get("code") or "")
            if em:
                by_email[em] = row
    seen_aids: set[str] = set()
    seen_sids: set[str] = set()
    return [_tid.ensure_agency_record_ids(by_email[em], seen_aids, seen_sids) for em in sorted(by_email.keys())]


def _load_qr_activation_logs(force_refresh: bool = False) -> list[dict[str, Any]]:
    try:
        rec = read_json_record("qr_activation_logs.json", default=[], force_refresh=force_refresh)
    except Exception:
        rec = []
    try:
        jdb = read_bucket_json("json_db/qr_activation_logs.json", default=[], force_refresh=force_refresh)
    except Exception:
        jdb = []
    merged: dict[str, dict[str, Any]] = {}
    for arr in (jdb if isinstance(jdb, list) else [], rec if isinstance(rec, list) else []):
        for item in arr:
            if not isinstance(item, dict):
                continue
            key = str(item.get("request_id") or item.get("timestamp") or secrets.token_hex(4))
            merged[key] = item
    rows = list(merged.values())
    rows.sort(key=lambda x: str(x.get("createdAt") or x.get("timestamp") or ""), reverse=True)
    return rows


def register_stakeholder_user(email: str, password: str, role: str, label: str, profile_obj: dict, stakeholder_id: str = "", agency_id: str = "", agency_name: str = "") -> tuple[dict, bool, str | None]:
    em = (email or "").strip().lower()
    safe_role = normalize_role(role) or "printer"
    now_iso = datetime.now(timezone.utc).isoformat()
    existing_users = load_stakeholder_users(force_refresh=True)
    taken_ids = {
        _tid.normalize_id(u.get("stakeholderId") or u.get("nizamId") or "")
        for u in existing_users
        if isinstance(u, dict) and str(u.get("email") or "").strip().lower() != em
    }
    raw_sid = _normalize_stakeholder_id(
        stakeholder_id
        or (profile_obj or {}).get("stakeholderId")
        or (profile_obj or {}).get("nizamId")
        or ""
    )
    if not raw_sid or raw_sid in taken_ids:
        clean_sid = _tid.generate_stakeholder_id(safe_role, taken_ids)
    else:
        clean_sid = raw_sid

    # Resolve linked agency from unified DB
    agencies = _load_agency_accounts(force_refresh=False)
    ws_now = load_workspace(force_refresh=False)
    ws_agencies = ws_now.get("agencies") if isinstance(ws_now.get("agencies"), list) else []
    req_aid = _tid.normalize_id(agency_id or (profile_obj or {}).get("agencyId") or (profile_obj or {}).get("agencyCode") or "")
    matched_ag = None
    for a in agencies + [x for x in ws_agencies if isinstance(x, dict)]:
        a_id = _tid.normalize_id(a.get("agencyId") or a.get("code") or a.get("nizamId") or "")
        if req_aid and a_id == req_aid:
            matched_ag = a
            break
    if not matched_ag and not req_aid:
        if agencies:
            matched_ag = agencies[-1]
        elif isinstance(ws_now.get("agency"), dict) and ws_now["agency"].get("code"):
            matched_ag = ws_now["agency"]

    resolved_aid = req_aid or _tid.normalize_id((matched_ag or {}).get("agencyId") or (matched_ag or {}).get("code") or (matched_ag or {}).get("nizamId") or "")
    resolved_aname = (agency_name or (profile_obj or {}).get("agencyName") or (matched_ag or {}).get("name") or (matched_ag or {}).get("label") or ((matched_ag or {}).get("agency") or {}).get("name") or "").strip()
    resolved_astk = _tid.normalize_id((matched_ag or {}).get("agencyStakeholderId") or (matched_ag or {}).get("stakeholderId") or ((matched_ag or {}).get("agency") or {}).get("agencyStakeholderId") or "")

    if isinstance(profile_obj, dict):
        profile_obj["stakeholderId"] = clean_sid
        profile_obj["nizamId"] = clean_sid
        profile_obj["agencyId"] = resolved_aid
        profile_obj["agencyCode"] = resolved_aid
        profile_obj["agencyName"] = resolved_aname
        profile_obj["agencyStakeholderId"] = resolved_astk

    user_record = {
        "email": em,
        "passwordHash": _hash_password(password),
        "role": safe_role,
        "label": label or safe_role.title(),
        "target": f"/portal/{safe_role}",
        "stakeholderId": clean_sid,
        "businessName": (profile_obj or {}).get("businessName") or "",
        "nizamId": clean_sid,
        "agencyId": resolved_aid,
        "agencyCode": resolved_aid,
        "agencyName": resolved_aname,
        "agencyStakeholderId": resolved_astk,
        "mobile": (profile_obj or {}).get("mobile") or "",
        "address": (profile_obj or {}).get("address") or "",
        "pincode": (profile_obj or {}).get("pincode") or "",
        **(
            {
                "coverageArea": str((profile_obj or {}).get("coverageArea") or "").strip(),
                "vehicleType": str((profile_obj or {}).get("vehicleType") or "").strip(),
                "vehicleName": str((profile_obj or {}).get("vehicleName") or "").strip(),
                "vehicleNumber": str((profile_obj or {}).get("vehicleNumber") or "").strip().upper(),
                "dlNumber": str((profile_obj or {}).get("dlNumber") or "").strip().upper(),
                "dlImageUrl": str((profile_obj or {}).get("dlImageUrl") or "").strip(),
                "dlImageName": str((profile_obj or {}).get("dlImageName") or "").strip(),
                "dlImageObjectKey": str((profile_obj or {}).get("dlImageObjectKey") or "").strip(),
                "dlImageIsSupabase": bool((profile_obj or {}).get("dlImageIsSupabase")),
            }
            if safe_role == "proof-runner"
            else {}
        ),
        "createdAt": now_iso,
        "updatedAt": now_iso,
    }
    persisted = False
    err_msg = None
    with _LOCK:
        _REGISTERED_USERS_MEM[em] = user_record
        filtered = [u for u in existing_users if str(u.get("email") or "").strip().lower() != em]
        filtered.insert(0, user_record)
        _write_local_users_file(filtered[:500])
        try:
            _local_write_doc("records/stakeholder_users.json", filtered[:500])
        except Exception:
            pass
        try:
            write_json_record("stakeholder_users.json", filtered[:500])
            write_bucket_json("json_db/stakeholder_users.json", filtered[:500])
            # Rebuild & persist unified identity registry so Agency, Boards & Proof Runner link this Stakeholder ID live
            reg = _tid.rebuild_identity_registry(
                agency_accounts=agencies,
                workspace_agencies=ws_agencies,
                stakeholder_users=filtered[:500],
                campaigns=ws_now.get("campaigns") if isinstance(ws_now.get("campaigns"), list) else [],
                qr_logs=_load_qr_activation_logs(force_refresh=False),
                existing_registry=read_json_record("identity_registry.json", default={}, force_refresh=False),
            )
            write_json_record("identity_registry.json", reg)
            write_bucket_json("json_db/identity_registry.json", reg)
            _mirror_to_postgres("taaraa_stakeholder_users", {
                "email": em,
                "password_hash": user_record["passwordHash"],
                "role": safe_role,
                "label": user_record["label"],
                "business_name": user_record["businessName"],
                "nizam_id": user_record["nizamId"],
                "mobile": user_record["mobile"],
                "address": user_record["address"],
                "pincode": user_record["pincode"],
                "created_at": now_iso,
                "updated_at": now_iso,
            }, on_conflict="email")
            if isinstance(profile_obj, dict) and profile_obj:
                save_stakeholder(safe_role, {"profile": profile_obj})
            append_workflow_event({
                "eventType": "STAKEHOLDER_REGISTERED",
                "role": safe_role,
                "details": {
                    "email": em,
                    "businessName": user_record["businessName"],
                    "stakeholderId": clean_sid,
                    "nizamId": clean_sid,
                    "agencyId": resolved_aid,
                    "agencyName": resolved_aname,
                },
            })
            _notify_peer_modules([
                "records/stakeholder_users.json",
                "json_db/stakeholder_users.json",
                "records/identity_registry.json",
                "json_db/identity_registry.json",
                f"records/stakeholders/{safe_role}.json",
            ])
            persisted = True
        except Exception as err:
            err_msg = str(err)
    return _sanitize_user_record(user_record), persisted, err_msg


def authenticate_stakeholder_user(email: str, password: str) -> tuple[dict | None, str]:
    em = (email or "").strip().lower()
    if not em or not password:
        return None, "MISSING_CREDENTIALS"
    # Always validate against live Supabase-persisted stakeholder accounts first
    email_found = False
    try:
        for u in load_stakeholder_users(force_refresh=True):
            if str(u.get("email") or "").strip().lower() == em:
                email_found = True
                if _verify_password(password, u.get("passwordHash") or u.get("password")):
                    return _sanitize_user_record(u), "OK"
                return None, "INVALID_PASSWORD"
    except Exception:
        pass
    # Fallback to built-in demo stakeholder accounts
    for acc in DEFAULT_DEMO_ACCOUNTS:
        if acc["email"] == em:
            email_found = True
            if hmac.compare_digest(acc["password"], password):
                return _sanitize_user_record(acc), "OK"
            return None, "INVALID_PASSWORD"
    return None, ("INVALID_PASSWORD" if email_found else "EMAIL_NOT_FOUND")


def load_wallet_transactions(force_refresh: bool = False) -> list:
    rec_rows = read_json_record("wallet_transactions.json", default=[], force_refresh=force_refresh)
    jdb_rows = read_bucket_json("json_db/wallet_transactions.json", default=[], force_refresh=force_refresh)
    seen = set()
    rows = []
    for item in (list(rec_rows or []) + list(jdb_rows or [])):
        if isinstance(item, dict):
            tid = str(item.get("id") or "")
            if tid and tid in seen:
                continue
            if tid:
                seen.add(tid)
            rows.append(item)
    rows.sort(key=lambda x: str(x.get("createdAt") or ""), reverse=True)
    return rows[:500]


def record_wallet_transaction(role: str, tx_type: str, amount: float, note: str = "", job_code: str = "", balance_after: float | None = None) -> dict:
    safe_role = normalize_role(role) or "printer"
    now_iso = datetime.now(timezone.utc).isoformat()
    safe_amount = _safe_float(amount, 0.0)
    safe_balance_after = _safe_optional_float(balance_after)
    tx = {
        "id": f"txn_{int(time.time() * 1000)}_{secrets.token_hex(3)}",
        "role": safe_role,
        "type": (tx_type or "credit").strip().lower(),
        "amount": round(safe_amount, 2),
        "balanceAfter": round(safe_balance_after, 2) if safe_balance_after is not None else None,
        "jobCode": job_code or "",
        "note": note or "",
        "status": "Completed",
        "createdAt": now_iso,
    }
    with _LOCK:
        rows = load_wallet_transactions(force_refresh=True)
        rows.insert(0, tx)
        trimmed = rows[:500]
        write_json_record("wallet_transactions.json", trimmed)
        write_bucket_json("json_db/wallet_transactions.json", trimmed)
        _mirror_to_postgres("taaraa_wallet_transactions", {
            "id": tx["id"],
            "role": safe_role,
            "tx_type": tx["type"],
            "amount": tx["amount"],
            "balance_after": tx["balanceAfter"],
            "job_code": tx["jobCode"],
            "note": tx["note"],
            "status": tx["status"],
            "created_at": now_iso,
        }, on_conflict="id")
        cur = load_stakeholder(safe_role, force_refresh=True)
        jobs = dict(cur.get("jobs") or {})
        role_txs = list(jobs.get("walletTransactions") or [])
        role_txs.insert(0, tx)
        patch: dict[str, Any] = {"jobs": {"walletTransactions": role_txs[:100]}}
        if safe_balance_after is not None:
            prof = dict(cur.get("profile") or {})
            prof["walletBalance"] = round(safe_balance_after, 2)
            patch["profile"] = prof
        save_stakeholder(safe_role, patch)
        append_workflow_event({
            "eventType": "WALLET_WITHDRAWAL" if tx["type"] == "withdrawal" else "WALLET_CREDIT",
            "role": safe_role,
            "jobCode": job_code or None,
            "details": tx,
        })
    return tx


def load_issue_reports(force_refresh: bool = False) -> list:
    rec_rows = read_json_record("issue_reports.json", default=[], force_refresh=force_refresh)
    jdb_rows = read_bucket_json("json_db/issue_reports.json", default=[], force_refresh=force_refresh)
    seen = set()
    rows = []
    for item in (list(rec_rows or []) + list(jdb_rows or [])):
        if isinstance(item, dict):
            iid = str(item.get("id") or "")
            if iid and iid in seen:
                continue
            if iid:
                seen.add(iid)
            rows.append(item)
    rows.sort(key=lambda x: str(x.get("createdAt") or ""), reverse=True)
    return rows[:500]


def record_issue_report(role: str, doc: dict) -> dict:
    safe_role = normalize_role(role) or "proof-runner"
    now_iso = datetime.now(timezone.utc).isoformat()
    item = {
        "id": f"iss_{int(time.time() * 1000)}_{secrets.token_hex(3)}",
        "role": safe_role,
        "campaignId": (doc or {}).get("campaignId") or "",
        "jobCode": (doc or {}).get("jobCode") or "",
        "assetCode": (doc or {}).get("assetCode") or "",
        "issueType": (doc or {}).get("issueType") or "Site Issue",
        "description": (doc or {}).get("description") or "",
        "photoUrl": (doc or {}).get("photoUrl") or "",
        "payoutAmount": _safe_float((doc or {}).get("payoutAmount"), 0.0),
        "reportedBy": (doc or {}).get("reportedBy") or "",
        "status": "Reported",
        "createdAt": now_iso,
    }
    with _LOCK:
        rows = load_issue_reports(force_refresh=True)
        rows.insert(0, item)
        trimmed = rows[:500]
        write_json_record("issue_reports.json", trimmed)
        write_bucket_json("json_db/issue_reports.json", trimmed)
        _mirror_to_postgres("taaraa_issue_reports", {
            "id": item["id"],
            "role": safe_role,
            "campaign_id": item["campaignId"],
            "job_code": item["jobCode"],
            "asset_code": item["assetCode"],
            "issue_type": item["issueType"],
            "description": item["description"],
            "photo_url": item["photoUrl"],
            "payout_amount": item["payoutAmount"],
            "reported_by": item["reportedBy"],
            "status": item["status"],
            "created_at": now_iso,
        }, on_conflict="id")
        cur = load_stakeholder(safe_role, force_refresh=True)
        jobs = dict(cur.get("jobs") or {})
        role_issues = list(jobs.get("issueReports") or [])
        role_issues.insert(0, item)
        save_stakeholder(safe_role, {"jobs": {"issueReports": role_issues[:100]}})
        append_workflow_event({
            "eventType": "ISSUE_REPORTED",
            "role": safe_role,
            "campaignId": item["campaignId"] or None,
            "jobCode": item["jobCode"] or None,
            "details": item,
        })
    return item


def get_db_overview() -> dict:
    with ThreadPoolExecutor(max_workers=12) as ex:
        f_ws = ex.submit(load_workspace, False)
        f_pipes = ex.submit(load_pipelines, False)
        f_proofs = ex.submit(load_proofs, False)
        f_events = ex.submit(load_workflow_events, False)
        f_app = ex.submit(load_app_state, False)
        f_sigs = ex.submit(load_board_signals, False)
        f_ibox = ex.submit(load_ibox_feeds, False)
        f_users = ex.submit(load_stakeholder_users, False)
        f_wtx = ex.submit(load_wallet_transactions, False)
        f_iss = ex.submit(load_issue_reports, False)
        f_roles = {r: ex.submit(load_stakeholder, r, False) for r in VALID_ROLES}

        ws = f_ws.result()
        pipelines = f_pipes.result()
        proofs = f_proofs.result()
        events = f_events.result()
        app_state = f_app.result()
        board_sigs = f_sigs.result()
        ibox_feeds = f_ibox.result()
        users = f_users.result()
        wallet_txs = f_wtx.result()
        issue_reports = f_iss.result()
        role_docs = {r: fut.result() for r, fut in f_roles.items()}

    imgs = compact_bucket_index(force_refresh=False)

    roles_summary = {}
    bw = _as_dict(_as_dict(app_state).get("boardWorkflow"))
    for r in VALID_ROLES:
        sdoc = _as_dict(role_docs.get(r))
        jobs = _as_dict(sdoc.get("jobs"))
        prof = _as_dict(sdoc.get("profile"))
        bw_active = 0
        bw_completed = 0
        for entry in bw.values():
            st = (entry.get("steps") or {}).get(r) if isinstance(entry, dict) else None
            if isinstance(st, dict):
                status = str(st.get("status") or "").lower()
                if status == "completed":
                    bw_completed += 1
                elif status in ("pending", "uploaded", "dispatched"):
                    bw_active += 1
        roles_summary[r] = {
            "completedJobs": len(jobs.get("completedJobs") or []) + bw_completed,
            "individualJobs": len(jobs.get("individualJobs") or []),
            "activeBoardJobs": bw_active,
            "walletBalance": prof.get("walletBalance"),
            "businessName": prof.get("businessName") or "",
            "hasProfile": bool(prof),
        }

    counts = {
        "workspace_campaigns": len(ws.get("campaigns") or []),
        "workspace_brands": len(ws.get("brands") or []),
        "workspace_partners": len(ws.get("partners") or []),
        "workspace_assets": len(ws.get("assets") or []),
        "workspace_orders": len(ws.get("orders") or []),
        "board_workflow": len(bw),
        "ibox_feeds": len(ibox_feeds),
        "pipelines": len(pipelines),
        "stakeholder_proofs": len(proofs),
        "stakeholder_users": len(users),
        "wallet_transactions": len(wallet_txs),
        "issue_reports": len(issue_reports),
        "workflow_events": len(events),
        "board_signals": len(board_sigs.get("byRole") or {}),
        "app_state": len(app_state),
        "images_bucket": int(imgs.get("count") or 0),
    }
    auth_state = get_supabase_auth_state()
    return {
        "provider": "supabase",
        "host": SUPABASE_URL.replace("https://", "").replace("http://", ""),
        "database": f"Supabase ({SUPABASE_BUCKET})",
        "bucket": SUPABASE_BUCKET,
        "publicUrl": SUPABASE_PUBLIC_BASE,
        "authMode": auth_state.get("mode", "unknown"),
        "canWrite": bool(auth_state.get("canWrite")),
        "secretKeyValid": bool(auth_state.get("secretKeyValid")),
        "warning": auth_state.get("warning"),
        "postgresMirror": get_postgres_mirror_status(),
        "tables": list(counts.keys()),
        "counts": counts,
        "rolesSummary": roles_summary,
        "totalRecords": sum(counts.values()),
    }


# ---------------------------------------------------------------------------
# Optional Non-Blocking Supabase Postgres REST Mirror & Cross-Module Engine
# ---------------------------------------------------------------------------

_PG_MIRROR_STATE: dict[str, Any] = {
    "enabled": True,
    "availableTables": {},
    "lastError": None,
}

_PIPELINE_STAGE_BY_ROLE = {
    "fabricator": "fabricator",
    "printer": "printing",
    "logistics": "logistics",
    "installer": "installing",
    "proof-runner": "campaign",
}


def get_postgres_mirror_status() -> dict:
    return {
        "enabled": bool(_PG_MIRROR_STATE.get("enabled")),
        "availableTables": dict(_as_dict(_PG_MIRROR_STATE.get("availableTables"))),
        "lastError": _PG_MIRROR_STATE.get("lastError"),
    }


def _mirror_to_postgres(table: str, row: dict, on_conflict: str = "id") -> bool:
    """Best-effort mirror of records to Supabase Postgres REST API when schema tables exist."""
    if not table or not isinstance(row, dict):
        return False
    if _SUPABASE_AUTH_STATE.get("mode") == "publishable-readonly" or not SUPABASE_SECRET_KEY:
        return False
    known = _PG_MIRROR_STATE.get("availableTables")
    if isinstance(known, dict) and known.get(table) is False:
        return False
    try:
        url = f"{SUPABASE_URL}/rest/v1/{quote(table, safe='')}"
        if on_conflict:
            url += f"?on_conflict={quote(on_conflict, safe=',')}"
        resp = _get_session().post(
            url,
            json=row,
            headers=_auth_headers({
                "Content-Type": "application/json",
                "Prefer": "resolution=merge-duplicates,return=minimal",
            }),
            timeout=6,
        )
        if resp.ok:
            if isinstance(known, dict):
                known[table] = True
            return True
        if resp.status_code in (401, 403, 404):
            if isinstance(known, dict):
                known[table] = False
            _PG_MIRROR_STATE["lastError"] = f"Postgres mirror ({table}) HTTP {resp.status_code}"
        return False
    except Exception as err:
        _PG_MIRROR_STATE["lastError"] = str(err)
        return False


def _get_adjacent_roles(role: str) -> tuple[dict | None, dict | None, dict | None]:
    norm = normalize_role(role)
    for idx, meta in enumerate(BOARD_PROCESS_SEQUENCE):
        if meta["role"] == norm:
            prev_m = BOARD_PROCESS_SEQUENCE[idx - 1] if idx > 0 else None
            next_m = BOARD_PROCESS_SEQUENCE[idx + 1] if idx + 1 < len(BOARD_PROCESS_SEQUENCE) else None
            return prev_m, meta, next_m
    return None, None, None


def _compute_workflow_progress(entry: dict) -> tuple[int, int, str, str]:
    steps = _as_dict(entry.get("steps"))
    done_count = 0
    current_role = ""
    for meta in BOARD_PROCESS_SEQUENCE:
        rk = meta["role"]
        st = _as_dict(steps.get(rk))
        status = str(st.get("status") or "pending").lower()
        if status == "completed":
            done_count += 1
        elif not current_role:
            current_role = rk
    pct = int(round((done_count / len(BOARD_PROCESS_SEQUENCE)) * 100))
    if done_count >= len(BOARD_PROCESS_SEQUENCE):
        camp_status = "Live"
        current_role = "completed"
    elif done_count > 0:
        camp_status = "In Production"
    else:
        camp_status = "Scheduled"
    return done_count, pct, current_role, camp_status


def complete_module_step_interconnect(campaign_id: str, role: str, details: dict | None = None) -> dict:
    """Atomically complete a stakeholder module step in Supabase and hand off to the next module."""
    safe_role = normalize_role(role)
    if not safe_role:
        raise ValueError("Invalid stakeholder role")
    det = details if isinstance(details, dict) else {}
    cid = (campaign_id or det.get("campaignId") or "").strip() or "CMP-004"
    prev_meta, curr_meta, next_meta = _get_adjacent_roles(safe_role)
    now_iso = datetime.now(timezone.utc).isoformat()
    completed_at_label = det.get("completedAt") or datetime.now(timezone.utc).strftime("%d %b %Y • %H:%M UTC")
    s1 = (det.get("space1Image") or det.get("proofPhoto") or "").strip()
    s2 = (det.get("space2Image") or det.get("secondPhoto") or "").strip()
    completed_by = (det.get("completedBy") or det.get("businessName") or "").strip()
    job_code = (det.get("jobCode") or "").strip()
    payout_amount = _safe_float(det.get("payoutAmount"), 0.0)
    balance_after = _safe_optional_float(det.get("balanceAfter"))

    with _LOCK:
        # 1. Load & update board_workflow + app_state
        ws = load_workspace(force_refresh=True)
        app_state = load_app_state(force_refresh=True)
        bw_map = dict(app_state.get("boardWorkflow") or {})
        matched_camp = next((c for c in (ws.get("campaigns") or []) if isinstance(c, dict) and str(c.get("id")) == cid), None)
        if not matched_camp:
            matched_camp = {
                "id": cid,
                "jobCode": job_code or f"JOB-{cid}",
                "name": det.get("campaignName") or cid,
                "brand": det.get("brandName") or "",
                "location": det.get("location") or "Chennai",
            }
        bw_map = ensure_workflow_entries_for_campaigns(bw_map, [matched_camp], ws.get("agency"))
        entry = dict(_as_dict(bw_map.get(cid)))
        steps = dict(_as_dict(entry.get("steps"), _build_empty_board_steps()))
        cur_step = dict(_as_dict(steps.get(safe_role)))
        cur_step.update({
            "step": curr_meta["step"] if curr_meta else cur_step.get("step", 1),
            "role": safe_role,
            "label": curr_meta["label"] if curr_meta else safe_role.title(),
            "processLabel": curr_meta["processLabel"] if curr_meta else "Process",
            "status": "completed",
            "space1Image": s1 or cur_step.get("space1Image"),
            "space2Image": s2 or cur_step.get("space2Image"),
            "completedAt": completed_at_label,
            "completedBy": completed_by or cur_step.get("completedBy") or "",
            "updatedAt": now_iso,
        })
        steps[safe_role] = cur_step

        # 2. Automatically unlock & hand off to the next module in the 5-stage sequence
        handoff_signal: dict[str, Any] | None = None
        next_role = next_meta["role"] if next_meta else None
        if next_meta and next_role:
            nxt_step = dict(_as_dict(steps.get(next_role)))
            if str(nxt_step.get("status") or "").lower() != "completed":
                nxt_step["status"] = "dispatched"
            nxt_step["handedOffFrom"] = safe_role
            nxt_step["handedOffFromLabel"] = curr_meta["label"] if curr_meta else safe_role.title()
            nxt_step["handedOffBy"] = completed_by
            nxt_step["handedOffAt"] = now_iso
            nxt_step["previousSpace1Image"] = cur_step.get("space1Image")
            nxt_step["previousSpace2Image"] = cur_step.get("space2Image")
            steps[next_role] = nxt_step

            sig_id = f"HND-{next_role[:3].upper()}-{int(time.time() * 1000) % 100000}"
            handoff_signal = {
                "signalId": sig_id,
                "boardId": BOARD_ID,
                "role": next_role,
                "campaignId": cid,
                "campaignName": entry.get("campaignName") or matched_camp.get("name") or cid,
                "brandName": entry.get("brandName") or matched_camp.get("brand") or "",
                "agencyName": entry.get("agencyName") or (ws.get("agency") or {}).get("name") or "Kraft Media Solutions",
                "agencyCode": entry.get("agencyCode") or (ws.get("agency") or {}).get("code") or "AGY-4827-1936",
                "jobCode": entry.get("jobCode") or job_code or f"JOB-{cid}",
                "processStep": next_meta["step"],
                "processLabel": next_meta["processLabel"],
                "handedOffFrom": safe_role,
                "handedOffFromLabel": curr_meta["label"] if curr_meta else safe_role.title(),
                "handedOffBy": completed_by,
                "handedOffAt": now_iso,
                "previousSpace1Image": cur_step.get("space1Image"),
                "previousSpace2Image": cur_step.get("space2Image"),
                "space1Image": nxt_step.get("space1Image"),
                "space2Image": nxt_step.get("space2Image"),
                "pushedAt": completed_at_label,
                "status": "ready_for_work",
            }

        entry["steps"] = steps
        entry["updatedAt"] = now_iso
        done_count, pct, active_role, camp_status = _compute_workflow_progress(entry)
        entry["completedStepsCount"] = done_count
        entry["progress"] = pct
        entry["activeRole"] = active_role
        entry["campaignStatus"] = camp_status
        bw_map[cid] = entry

        write_bucket_json("json_db/board_workflow.json", bw_map)
        app_state["boardWorkflow"] = bw_map
        write_json_record("app_state.json", app_state)
        write_bucket_json("json_db/app_state.json", app_state)

        # 3. Update workspace campaign progress & status so Main Agency App stays in sync
        updated_campaigns = []
        found_camp = False
        for c in (ws.get("campaigns") or []):
            if isinstance(c, dict) and str(c.get("id")) == cid:
                c_copy = dict(c)
                c_copy["progress"] = max(int(c_copy.get("progress") or 0), pct)
                c_copy["status"] = camp_status
                c_copy["activeModule"] = active_role
                c_copy["lastCompletedRole"] = safe_role
                c_copy["updatedAt"] = now_iso
                updated_campaigns.append(c_copy)
                found_camp = True
            else:
                updated_campaigns.append(c)
        if found_camp:
            save_workspace_payload({"campaigns": updated_campaigns, "lastUpdated": now_iso})

        # 4. Update board signals (mark current role completed & push handoff to next role)
        cur_sigs = load_board_signals(force_refresh=True)
        by_role_sig = dict(cur_sigs.get("byRole") or {})
        cur_role_sig = by_role_sig.get(safe_role)
        if isinstance(cur_role_sig, dict) and cur_role_sig.get("campaignId") == cid:
            done_sig = dict(cur_role_sig)
            done_sig["status"] = "completed"
            done_sig["completedAt"] = completed_at_label
            done_sig["completedBy"] = completed_by
            by_role_sig[safe_role] = done_sig
        if handoff_signal and next_role:
            by_role_sig[next_role] = handoff_signal
        all_sig = dict(cur_sigs.get("all") or {})
        all_sig["boardId"] = all_sig.get("boardId") or BOARD_ID
        all_sig["lastUpdated"] = now_iso
        all_sig["byRole"] = by_role_sig
        save_board_signals(next_role or safe_role, handoff_signal or by_role_sig.get(safe_role), all_sig)

        # 5. Update pipelines.json stage for current role + next role
        pipelines = load_pipelines(force_refresh=True)
        pdoc: dict[str, Any] = dict(_as_dict(pipelines.get(cid), {"campaignId": cid, "stages": {}}))
        stages = dict(_as_dict(pdoc.get("stages")))
        curr_stage_key = _PIPELINE_STAGE_BY_ROLE.get(safe_role, safe_role)
        curr_stage = dict(_as_dict(stages.get(curr_stage_key)))
        curr_stage["status"] = "completed"
        curr_stage["completedAt"] = completed_at_label
        curr_stage["completedBy"] = completed_by
        if s1:
            curr_stage["proofPhoto"] = s1
        if s2:
            if safe_role == "printer":
                curr_stage["installerPhoto"] = s2
            elif safe_role == "logistics":
                curr_stage["deliveryPhoto"] = s2
            elif safe_role == "proof-runner":
                curr_stage["eveningPhoto"] = s2
            else:
                curr_stage["handoverPhoto"] = s2
        stages[curr_stage_key] = curr_stage
        if next_role:
            nxt_stage_key = _PIPELINE_STAGE_BY_ROLE.get(next_role, next_role)
            nxt_stage = dict(_as_dict(stages.get(nxt_stage_key)))
            if nxt_stage.get("status") != "completed":
                nxt_stage["status"] = "in_progress"
                nxt_stage["handedOffFrom"] = safe_role
                nxt_stage["handedOffAt"] = now_iso
            stages[nxt_stage_key] = nxt_stage
        pdoc["stages"] = stages
        pdoc["progress"] = pct
        pdoc["activeRole"] = active_role
        pdoc["lastUpdated"] = now_iso
        save_pipeline_doc(cid, pdoc)

        # 6. Record both Space 1 & Space 2 proofs in stakeholder_proofs.json
        for slot_num, img_url in ((1, s1), (2, s2)):
            if img_url:
                append_proof({
                    "role": safe_role,
                    "slot": slot_num,
                    "campaignId": cid,
                    "jobCode": entry.get("jobCode") or job_code,
                    "imageUrl": img_url,
                    "isSupabase": is_supabase_url(img_url),
                    "note": f"Interconnected completion ({curr_meta['label'] if curr_meta else safe_role}) Space {slot_num}",
                })

        # 7. Record wallet transaction if payoutAmount provided
        wallet_tx: dict[str, Any] | None = None
        if payout_amount > 0:
            wallet_tx = record_wallet_transaction(
                role=safe_role,
                tx_type="credit",
                amount=payout_amount,
                note=f"Module settlement ({curr_meta['label'] if curr_meta else safe_role}): {entry.get('campaignName') or cid}",
                job_code=entry.get("jobCode") or job_code,
                balance_after=balance_after,
            )

        # 8. Record unified cross-module handoff event
        append_workflow_event({
            "eventType": "MODULE_HANDOFF" if next_role else "CAMPAIGN_ALL_MODULES_COMPLETED",
            "role": safe_role,
            "campaignId": cid,
            "jobCode": entry.get("jobCode") or job_code,
            "brand": entry.get("brandName") or "",
            "details": {
                "fromRole": safe_role,
                "toRole": next_role or "completed",
                "completedBy": completed_by,
                "progress": pct,
                "campaignStatus": camp_status,
                "payoutAmount": payout_amount,
            },
        })

        # 8b. Auto-populate iBox Completed module images (Slots 1-4) once Installer or Proof Runner completes
        ibox_synced: dict[str, Any] | None = None
        if safe_role in ("installer", "proof-runner") or done_count >= len(BOARD_PROCESS_SEQUENCE):
            try:
                ibox_synced = sync_completed_campaign_to_ibox(cid, entry, day=1)
                if ibox_synced:
                    entry["ibox"] = ibox_synced
                    if isinstance(ibox_synced.get("days"), dict):
                        entry["dailyProofs"] = ibox_synced["days"]
            except Exception:
                pass

        # 9. Best-effort mirror to Supabase Postgres REST tables (if provisioned)
        _mirror_to_postgres("taaraa_board_workflows", {
            "campaign_id": cid,
            "job_code": entry.get("jobCode") or "",
            "campaign_name": entry.get("campaignName") or cid,
            "brand_name": entry.get("brandName") or "",
            "progress": pct,
            "active_role": active_role,
            "status": camp_status,
            "steps_json": steps,
            "updated_at": now_iso,
        }, on_conflict="campaign_id")

        # 10. Mirror completion onto stakeholder record & push live trigger to TAARAA TRIGGER + peers
        try:
            job_id_key = f"exchange-{cid}"
            sdoc = load_stakeholder(safe_role, force_refresh=True)
            s_jobs = dict(_as_dict(sdoc.get("jobs")))
            comp_map = dict(_as_dict(s_jobs.get("completedAgencyJobIds")))
            comp_map[job_id_key] = True
            s_jobs["completedAgencyJobIds"] = comp_map
            on_proc = dict(_as_dict(s_jobs.get("onProcessAgencyJobIds")))
            on_proc.pop(job_id_key, None)
            s_jobs["onProcessAgencyJobIds"] = on_proc
            acc_map = dict(_as_dict(s_jobs.get("acceptedAgencyJobIds")))
            acc_map[job_id_key] = True
            s_jobs["acceptedAgencyJobIds"] = acc_map
            if s1:
                p1 = dict(_as_dict(s_jobs.get("jobCompletionProofs")))
                p1[job_id_key] = s1
                s_jobs["jobCompletionProofs"] = p1
            if s2:
                p2 = dict(_as_dict(s_jobs.get("jobInstallerProofs")))
                p2[job_id_key] = s2
                s_jobs["jobInstallerProofs"] = p2
            sdoc["role"] = safe_role
            sdoc["jobs"] = s_jobs
            sdoc["updatedAt"] = now_iso
            write_json_record(f"stakeholders/{safe_role}.json", sdoc)
            write_bucket_json(f"json_db/stakeholders/{safe_role}/jobs.json", s_jobs)
        except Exception:
            pass

        _bump_sync_version(f"diy_completed:{safe_role}:{cid}")
        _trigger_board_hub({
            "action": "completed",
            "role": safe_role,
            "campaignId": cid,
            "jobCode": entry.get("jobCode") or job_code,
            "campaignName": entry.get("campaignName") or cid,
            "brandName": entry.get("brandName") or "",
            "agencyName": entry.get("agencyName") or "",
            "agencyCode": entry.get("agencyCode") or "",
            "space1Image": s1 or "",
            "space2Image": s2 or "",
            "triggeredBy": completed_by,
        })
        _notify_peer_modules([
            "json_db/board_workflow.json",
            "records/app_state.json",
            "json_db/app_state.json",
            "records/board_signals.json",
            "json_db/board_signals.json",
            "records/workspace.json",
            "json_db/campaigns.json",
            f"records/stakeholders/{safe_role}.json",
            *([f"records/stakeholders/{next_role}.json"] if next_role else []),
        ])

        return {
            "success": True,
            "campaignId": cid,
            "completedRole": safe_role,
            "nextRole": next_role,
            "nextRoleLabel": next_meta["label"] if next_meta else None,
            "progress": pct,
            "completedStepsCount": done_count,
            "campaignStatus": camp_status,
            "boardWorkflowEntry": entry,
            "handoffSignal": handoff_signal,
            "walletTransaction": wallet_tx,
        }


def dispatch_module_handoff(campaign_id: str, from_role: str, to_role: str | None = None, details: dict | None = None) -> dict:
    """Explicitly dispatch a cross-module handoff signal & proofs in Supabase."""
    safe_from = normalize_role(from_role)
    if not safe_from:
        raise ValueError("Invalid source role")
    _, curr_meta, default_next = _get_adjacent_roles(safe_from)
    safe_to = normalize_role(to_role or "") or (default_next["role"] if default_next else "")
    if not safe_to:
        raise ValueError("No target module available for handoff")
    _, target_meta, _ = _get_adjacent_roles(safe_to)
    det = details if isinstance(details, dict) else {}
    cid = (campaign_id or "").strip() or "CMP-004"
    now_iso = datetime.now(timezone.utc).isoformat()
    pushed_label = datetime.now(timezone.utc).strftime("%d %b %Y • %H:%M UTC")

    with _LOCK:
        app_state = load_app_state(force_refresh=True)
        bw_map = dict(app_state.get("boardWorkflow") or {})
        entry = dict(_as_dict(bw_map.get(cid)))
        steps = dict(_as_dict(entry.get("steps"), _build_empty_board_steps()))
        from_step = dict(_as_dict(steps.get(safe_from)))
        to_step = dict(_as_dict(steps.get(safe_to)))
        if str(to_step.get("status") or "").lower() != "completed":
            to_step["status"] = "dispatched"
        to_step["handedOffFrom"] = safe_from
        to_step["handedOffFromLabel"] = curr_meta["label"] if curr_meta else safe_from.title()
        to_step["handedOffBy"] = det.get("handedOffBy") or from_step.get("completedBy") or ""
        to_step["handedOffAt"] = now_iso
        to_step["previousSpace1Image"] = det.get("space1Image") or from_step.get("space1Image")
        to_step["previousSpace2Image"] = det.get("space2Image") or from_step.get("space2Image")
        steps[safe_to] = to_step
        entry["campaignId"] = cid
        entry["steps"] = steps
        entry["updatedAt"] = now_iso
        bw_map[cid] = entry
        write_bucket_json("json_db/board_workflow.json", bw_map)
        app_state["boardWorkflow"] = bw_map
        write_json_record("app_state.json", app_state)
        write_bucket_json("json_db/app_state.json", app_state)

        signal = {
            "signalId": f"HND-{safe_to[:3].upper()}-{int(time.time() * 1000) % 100000}",
            "boardId": BOARD_ID,
            "role": safe_to,
            "campaignId": cid,
            "campaignName": entry.get("campaignName") or det.get("campaignName") or cid,
            "brandName": entry.get("brandName") or det.get("brandName") or "",
            "jobCode": entry.get("jobCode") or det.get("jobCode") or f"JOB-{cid}",
            "processStep": target_meta["step"] if target_meta else 1,
            "processLabel": target_meta["processLabel"] if target_meta else "Process",
            "handedOffFrom": safe_from,
            "handedOffFromLabel": curr_meta["label"] if curr_meta else safe_from.title(),
            "handedOffBy": to_step["handedOffBy"],
            "handedOffAt": now_iso,
            "previousSpace1Image": to_step.get("previousSpace1Image"),
            "previousSpace2Image": to_step.get("previousSpace2Image"),
            "pushedAt": pushed_label,
            "status": "ready_for_work",
            "note": det.get("note") or f"Handed off from {curr_meta['label'] if curr_meta else safe_from}",
        }
        cur_sigs = load_board_signals(force_refresh=True)
        by_role_sig = dict(cur_sigs.get("byRole") or {})
        by_role_sig[safe_to] = signal
        all_sig = dict(cur_sigs.get("all") or {})
        all_sig["boardId"] = all_sig.get("boardId") or BOARD_ID
        all_sig["lastUpdated"] = now_iso
        all_sig["byRole"] = by_role_sig
        save_board_signals(safe_to, signal, all_sig)
        append_workflow_event({
            "eventType": "MODULE_HANDOFF",
            "role": safe_from,
            "campaignId": cid,
            "jobCode": signal["jobCode"],
            "brand": signal["brandName"],
            "details": {"fromRole": safe_from, "toRole": safe_to, "note": signal["note"]},
        })
        return {"success": True, "signal": signal, "boardWorkflowEntry": entry}


def build_interconnect_matrix(limit_events: int = 25) -> dict:
    """Return the unified real-time cross-module interconnection matrix from Supabase."""
    with ThreadPoolExecutor(max_workers=10) as ex:
        f_ws = ex.submit(load_workspace, False)
        f_app = ex.submit(load_app_state, False)
        f_sigs = ex.submit(load_board_signals, False)
        f_events = ex.submit(load_workflow_events, False)
        f_issues = ex.submit(load_issue_reports, False)
        f_wtx = ex.submit(load_wallet_transactions, False)
        f_roles = {r: ex.submit(load_stakeholder, r, False) for r in VALID_ROLES}

        ws = f_ws.result()
        app_state = f_app.result()
        board_sigs = f_sigs.result()
        events = f_events.result()
        issues = f_issues.result()
        wallet_txs = f_wtx.result()
        role_docs = {r: fut.result() for r, fut in f_roles.items()}

    app_state_d = _as_dict(app_state)
    bw_map = ensure_workflow_entries_for_campaigns(
        app_state_d.get("boardWorkflow"),
        ws.get("campaigns") or [],
        _as_dict(ws).get("agency"),
        brand_creatives_map=_as_dict(app_state_d.get("brandCreativesMap")),
        ibox_feeds_map=_as_dict(app_state_d.get("iboxFeeds")),
    )

    campaigns_matrix = []
    module_stats: dict[str, dict[str, Any]] = {
        m["role"]: {
            "step": m["step"],
            "role": m["role"],
            "label": m["label"],
            "processLabel": m["processLabel"],
            "completed": 0,
            "active": 0,
            "pending": 0,
            "incomingHandoffs": 0,
            "individualJobs": len(((role_docs.get(m["role"]) or {}).get("jobs") or {}).get("individualJobs") or []),
            "walletBalance": ((role_docs.get(m["role"]) or {}).get("profile") or {}).get("walletBalance"),
            "businessName": ((role_docs.get(m["role"]) or {}).get("profile") or {}).get("businessName") or "",
            "latestSignal": (board_sigs.get("byRole") or {}).get(m["role"]),
        }
        for m in BOARD_PROCESS_SEQUENCE
    }

    for cid, entry in bw_map.items():
        if not isinstance(entry, dict):
            continue
        done_count, pct, active_role, camp_status = _compute_workflow_progress(entry)
        steps_out = []
        raw_steps = _as_dict(entry.get("steps"))
        for m in BOARD_PROCESS_SEQUENCE:
            rk = m["role"]
            st = _as_dict(raw_steps.get(rk))
            status = str(st.get("status") or "pending").lower()
            if status == "completed":
                module_stats[rk]["completed"] += 1
            elif status in ("dispatched", "uploaded", "ready_for_work"):
                module_stats[rk]["active"] += 1
                if st.get("handedOffFrom"):
                    module_stats[rk]["incomingHandoffs"] += 1
            else:
                module_stats[rk]["pending"] += 1
            steps_out.append({
                "step": m["step"],
                "role": rk,
                "label": m["label"],
                "processLabel": m["processLabel"],
                "status": status,
                "space1Image": st.get("space1Image"),
                "space2Image": st.get("space2Image"),
                "completedAt": st.get("completedAt"),
                "completedBy": st.get("completedBy"),
                "handedOffFrom": st.get("handedOffFrom"),
                "handedOffAt": st.get("handedOffAt"),
                "previousSpace1Image": st.get("previousSpace1Image"),
                "previousSpace2Image": st.get("previousSpace2Image"),
            })
        campaigns_matrix.append({
            "campaignId": cid,
            "jobCode": entry.get("jobCode") or f"JOB-{cid}",
            "campaignName": entry.get("campaignName") or cid,
            "brandName": entry.get("brandName") or "",
            "location": entry.get("location") or "Chennai",
            "agencyName": entry.get("agencyName") or "",
            "creativeUrl": entry.get("creativeUrl") or entry.get("brandCreativeUrl") or "",
            "completedSteps": done_count,
            "totalSteps": len(BOARD_PROCESS_SEQUENCE),
            "progress": pct,
            "activeRole": active_role,
            "status": camp_status,
            "updatedAt": entry.get("updatedAt") or entry.get("createdAt") or "",
            "steps": steps_out,
        })

    campaigns_matrix.sort(key=lambda c: (str(c.get("updatedAt") or ""), str(c.get("campaignId") or "")), reverse=True)
    auth_state = get_supabase_auth_state()
    return {
        "success": True,
        "provider": "supabase",
        "host": SUPABASE_URL.replace("https://", "").replace("http://", ""),
        "bucket": SUPABASE_BUCKET,
        "authMode": auth_state.get("mode", "unknown"),
        "canWrite": bool(auth_state.get("canWrite")),
        "warning": auth_state.get("warning"),
        "postgresMirror": get_postgres_mirror_status(),
        "connectedApps": {
            "mainAppUrl": MAIN_APP_URL,
            "boardSiteUrl": BOARD_SITE_URL,
            "boardId": BOARD_ID,
        },
        "sequence": list(BOARD_PROCESS_SEQUENCE),
        "modules": [module_stats[m["role"]] for m in BOARD_PROCESS_SEQUENCE],
        "campaigns": campaigns_matrix,
        "recentEvents": events[:limit_events],
        "openIssues": issues[:20],
        "recentTransactions": wallet_txs[:20],
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }



def _serialize_value(val: Any) -> Any:
    if isinstance(val, datetime):
        return val.isoformat()
    if isinstance(val, list):
        return [_serialize_value(v) for v in val]
    if isinstance(val, dict):
        return {k: _serialize_value(v) for k, v in val.items() if k != "_id"}
    return val


def _clean_doc(doc: Any, include_id: bool = False) -> dict[str, Any] | None:
    if not doc:
        return None
    cleaned = {}
    if include_id and "id" in doc:
        cleaned["id"] = str(doc["id"])
    for k, v in doc.items():
        if k == "_id":
            continue
        cleaned[k] = _serialize_value(v)
    return cleaned


def build_role_prompt(
    role: str,
    slot: int,
    brand_name: str = "RAMRAJ COTTON",
    artwork_desc: str = "",
    location: str = "",
) -> str:
    brand_ctx = f" Campaign brand: {brand_name}." if brand_name else ""
    loc_ctx = f" Location atmosphere: {location}, India." if location and location.strip() else " Location atmosphere: urban commercial India."
    art_ctx = f" Artwork details: {artwork_desc.strip()}" if artwork_desc and artwork_desc.strip() else ""
    photo_style = (
        "Shot on a full-frame 35mm DSLR camera with a 35mm f/3.2 lens, true-to-life documentary commercial photography, "
        "natural color grading, authentic real-world surface textures (matte flex vinyl grain, tension folds, galvanized steel welds, concrete dust, realistic fabric creases, natural skin texture), "
        "natural shadows and reflections, subtle optical depth of field. "
        "Strictly NOT CGI, NOT a 3D render, NOT an illustration, no fake glow, no artificial HUD overlays, no watermarks, no stock-photo stiffness."
    )
    ref_rule = (
        "CRITICAL REFERENCE FIDELITY: Use the EXACT campaign poster/artwork from the provided reference image verbatim. "
        "Preserve 100% of its logos, exact text spelling, typography, colors, faces/products, and layout with zero redesign or distortion, "
        "mapped naturally onto the physical surface in true perspective and real-world lighting."
    )

    if role == "printer":
        if slot == 1:
            return (
                f"{ref_rule} "
                "Generate a candid, ultra-realistic documentary photograph inside a working commercial large-format print shop in India. "
                "An industrial roll-to-roll solvent/UV digital flex printer has just finished printing the campaign banner; "
                "the freshly printed matte vinyl sheet drapes smoothly off the front platen across the take-up roller, showing realistic slight vinyl sheen, "
                "crisp ink saturation, and the complete, sharply legible poster matching the reference image 100%. "
                "A print technician stands to one side checking color alignment. Overhead LED workshop tubes mixed with window daylight, ink bottles and vinyl rolls softly blurred in the background. "
                f"{photo_style}{brand_ctx}{loc_ctx}{art_ctx}"
            )
        return (
            f"{ref_rule} "
            "Generate a candid documentary photograph inside a commercial print hub dispatch area. "
            "A print operator is handing over the freshly printed large-format flex banner to an outdoor signage installer across a wide wooden inspection table. "
            "The banner is partially unrolled across the table between them so the exact uploaded campaign poster is prominently visible and completely legible with natural flex drape and soft shadows. "
            "Cardboard core tubes, packing tape, and large printers softly blurred in the background, illuminated by natural daylight from an open bay door. "
            f"{photo_style}{brand_ctx}{loc_ctx}{art_ctx}"
        )

    if role == "fabricator":
        if slot == 1:
            return (
                f"{ref_rule} "
                "Generate a candid, ultra-realistic documentary photograph inside an Indian outdoor signage & metal fabrication workshop. "
                "A newly built heavy-duty galvanized MS steel hoarding/backlit light-box frame rests on steel workshop trestles, "
                "with the exact campaign banner from the reference image stretched taut across the front face showing realistic corner grommets, subtle matte flex texture, and clean welded steel trim. "
                "Authentic workshop background softly out of focus with steel angles, welding tools, measuring tape, and natural daylight streaming through high industrial windows. "
                f"{photo_style}{brand_ctx}{loc_ctx}{art_ctx}"
            )
        return (
            f"{ref_rule} "
            "Generate a candid documentary photograph at the sunlit concrete loading bay of a signage fabrication workshop. "
            "A fabricator and a logistics worker in casual Indian workwear are lifting and loading the finished framed signage panel onto the open flatbed of a commercial pickup/tempo truck. "
            "The poster face is clearly angled toward the camera with protective foam corners and tie-down straps along the edges only—never covering the artwork—showing every logo and text crisp and legible in natural daylight. "
            f"{photo_style}{brand_ctx}{loc_ctx}{art_ctx}"
        )

    if role == "logistics":
        if slot == 1:
            return (
                f"{ref_rule} "
                "Generate a candid documentary street photograph beside an urban Indian outdoor hoarding site in bright natural daylight. "
                "A logistics worker in a neat polo/vest is unloading the framed signage panel and partially unrolled campaign flex banner from the back of a commercial delivery van/pickup truck "
                "and handing it to an installer holding a clipboard. The campaign poster artwork from the reference image is clearly visible and sharp in natural sunlight. "
                "Realistic Indian commercial street background with parked two-wheelers, trees, and storefronts softly blurred. "
                f"{photo_style}{brand_ctx}{loc_ctx}{art_ctx}"
            )
        return (
            f"{ref_rule} "
            "Generate a candid documentary photograph at an outdoor commercial billboard site in natural afternoon daylight. "
            "The delivered fabricated steel display unit and freshly printed campaign flex banner sit neatly staged near the base of the billboard site next to the delivery truck, "
            "while the logistics coordinator and site installer verify the delivery checklist together. "
            "The poster face is clearly visible toward the camera with exact colors, logo, and typography matching the reference image. "
            f"{photo_style}{brand_ctx}{loc_ctx}{art_ctx}"
        )

    if role == "installer":
        if slot == 1:
            return (
                f"{ref_rule} "
                "Generate a candid documentary photograph at an outdoor billboard staging area. "
                "An installer wearing a yellow safety helmet and high-visibility reflective vest is inspecting the tensioned campaign flex banner and steel mounting frame before hoisting. "
                "The exact uploaded campaign poster from the reference image is crisp, unobstructed, and fully legible in natural daylight, with rigging ropes, aluminum ladders, and urban commercial surroundings softly blurred behind. "
                f"{photo_style}{brand_ctx}{loc_ctx}{art_ctx}"
            )
        return (
            f"{ref_rule} "
            "Generate a crisp, ultra-realistic street-level documentary photograph of a freshly installed large-format outdoor unipole billboard mounted on a heavy steel structure along a busy urban Indian commercial avenue in clear daylight. "
            "The billboard face displays the exact uploaded campaign poster stretched taut and wrinkle-free, topped with angled LED floodlight arms and a steel maintenance catwalk beneath. "
            "An installer in a hard hat and reflective safety vest stands cleanly off to the lower side looking up at the completed hoarding. "
            "Natural blue sky with light clouds, realistic street traffic, trees, and commercial buildings in authentic perspective. "
            f"{photo_style}{brand_ctx}{loc_ctx}{art_ctx}"
        )

    if role == "proof-runner":
        if slot == 1:
            return (
                f"{ref_rule} "
                "Generate an ultra-realistic over-the-shoulder close-up documentary photograph of a field auditor's hand holding a modern smartphone outdoors pointed up at a live mounted outdoor billboard. "
                "The smartphone screen displays a clean live camera viewfinder framing the billboard and a small corner QR tag, "
                "while the actual mounted billboard in the background clearly and sharply displays the exact campaign artwork from the reference image in bright natural daylight. "
                "Crisp focus on the phone screen and clearly recognizable billboard behind it, natural sunlight reflections on the glass, authentic outdoor bokeh. "
                f"{photo_style}{brand_ctx}{loc_ctx}{art_ctx}"
            )
        return (
            f"{ref_rule} "
            "Generate a candid documentary photograph on a sunlit urban Indian avenue. "
            "A certified field Proof Runner auditor wearing a neat reflective safety vest stands in the lower foreground angled toward a large mounted outdoor unipole billboard, "
            "holding up a smartphone to photograph and verify the live campaign display. "
            "The overhead billboard displays the exact uploaded campaign poster from the reference image clearly, crisply, and completely readable in natural daylight. "
            f"{photo_style}{brand_ctx}{loc_ctx}{art_ctx}"
        )

    if role == "completed":
        if slot == 1:
            return (
                f"{ref_rule} "
                "Generate a crisp street-level commercial documentary photograph of the completed outdoor hoarding installation along a clean modern commercial avenue in bright natural daylight, "
                "displaying the exact uploaded campaign poster stretched taut and legible. "
                f"{photo_style}{brand_ctx}{loc_ctx}{art_ctx}"
            )
        return (
            f"{ref_rule} "
            f"Generate a realistic executive documentary photograph of a modern corporate agency review table with a digital tablet showing live billboard proof photos for {brand_name}. "
            f"{photo_style}{loc_ctx}{art_ctx}"
        )

    if role == "daily-audit":
        if slot == 1:
            return (
                f"{ref_rule} "
                "Generate an ultra-realistic wide-angle documentary photograph captured at 8:30 AM crisp morning sunlight from an elevated fixed monitoring camera angle "
                "looking directly at a large outdoor highway unipole billboard clearly displaying the exact campaign poster from the reference image. "
                f"{photo_style}{brand_ctx}{loc_ctx}{art_ctx}"
            )
        if slot == 2:
            return (
                f"{ref_rule} "
                "Generate an ultra-realistic wide-angle documentary photograph captured at 7:45 PM dusk/evening from an elevated fixed monitoring camera angle "
                "looking directly at a large outdoor highway unipole billboard brightly illuminated by overhead LED floodlights against a deep twilight sky, vividly displaying the exact campaign poster from the reference image. "
                f"{photo_style}{brand_ctx}{loc_ctx}{art_ctx}"
            )
        if slot == 3:
            return (
                f"{ref_rule} "
                "Generate an ultra-realistic ground-level street documentary photograph taken in bright 10:30 AM morning daylight looking up at a large mounted outdoor unipole billboard "
                "displaying the exact campaign poster from the reference image, with a field Proof Runner inspector in a reflective safety vest logging verification in the foreground. "
                f"{photo_style}{brand_ctx}{loc_ctx}{art_ctx}"
            )
        return (
            f"{ref_rule} "
            "Generate an ultra-realistic ground-level night documentary photograph taken at 8:15 PM looking up at a brightly floodlit outdoor unipole billboard "
            "displaying the exact campaign poster from the reference image under crisp overhead LED spotlights, with a field Proof Runner inspector in a reflective safety vest logging verification in the foreground. "
            f"{photo_style}{brand_ctx}{loc_ctx}{art_ctx}"
        )

    return (
        f"{ref_rule} "
        f"Generate a candid, ultra-realistic commercial documentary photograph of a real-world outdoor advertising production scene for {brand_name}. "
        f"{photo_style}{loc_ctx}{art_ctx}"
    )


# =========================================================
# Standalone Stakeholder Portal Page Routes
# =========================================================

STAKEHOLDER_UI_ROLES = ("printer", "fabricator", "logistics", "installer", "proof-runner")
ROLE_TITLES = {
    "printer": "Printer",
    "fabricator": "Fabricator",
    "logistics": "Logistic",
    "installer": "Installer",
    "proof-runner": "Proof Runner",
}


def _is_authenticated() -> bool:
    return bool(session.get("authenticated") and session.get("email"))


@app.route("/")
def page_root():
    if not _is_authenticated():
        return redirect("/signin")
    requested_role = normalize_role(request.args.get("role", "")) or normalize_role(session.get("role", ""))
    safe_role = requested_role if requested_role in STAKEHOLDER_UI_ROLES else "printer"
    initial_screen = request.args.get("screen", "")
    return render_template(
        "stakeholder_portal.html",
        role=safe_role,
        initial_screen=initial_screen,
        page_title="TAARAA DIY",
    )


@app.route("/signin")
def page_signin():
    if _is_authenticated():
        return redirect("/")
    return render_template("signin.html", page_title="Sign In | TAARAA DIY")


@app.route("/register")
@app.route("/register/")
def page_register():
    return render_template("register.html", page_title="Register | TAARAA DIY")


@app.route("/roles")
@app.route("/roles/")
def page_roles():
    return redirect("/")


@app.route("/portal")
@app.route("/portal/")
def page_portal_root():
    return redirect("/")


@app.route("/partner-login")
@app.route("/partner-login/")
def page_partner_login_root():
    return redirect("/")


@app.route("/dashboard")
def page_dashboard():
    if not _is_authenticated():
        return redirect("/signin")
    role = normalize_role(session.get("role", "")) or "proof-runner"
    return redirect(f"/portal/{role}")


@app.route("/portal/<role>")
@app.route("/partner-login/<role>")
def page_stakeholder_portal(role):
    norm_req = normalize_role(role) or role
    if not _is_authenticated():
        return redirect("/signin")
    safe_role = norm_req if norm_req in STAKEHOLDER_UI_ROLES else (normalize_role(session.get("role", "")) or "printer")
    initial_screen = request.args.get("screen", "")
    role_title = ROLE_TITLES.get(safe_role, "Workspace")
    page_heading = "TAARAA Proof Runner" if safe_role == "proof-runner" else "TAARAA DIY"
    return render_template(
        "stakeholder_portal.html",
        role=safe_role,
        initial_screen=initial_screen,
        page_title=f"{role_title} | {page_heading}",
    )


@app.route("/assets/<path:filename>")
def serve_asset(filename):
    return send_from_directory(ASSETS_DIR, filename)


@app.route("/favicon.ico")
def serve_favicon():
    return send_from_directory(STATIC_DIR, "favicon.ico")


@app.route("/favicon.png")
def serve_favicon_png():
    return send_from_directory(os.path.join(STATIC_DIR, "images"), "favicon.png")


@app.errorhandler(404)
def page_not_found(e):
    return render_template("404.html", page_title="Page Not Found | TAARAA DIY"), 404


# =========================================================
# Supabase Unified JSON Database API Routes (TaaraOS/records)
# =========================================================

@app.route("/api/db", methods=["GET"])
@app.route("/api/db/health", methods=["GET"])
def api_db_health():
    connected, _bucket_info, latency_ms, err = check_bucket_health()
    auth_state = get_supabase_auth_state()
    if connected:
        try:
            overview = get_db_overview()
            return jsonify({
                "connected": True,
                "supabaseUrl": SUPABASE_URL,
                "databaseConnected": _use_db_table(),
                "databaseTable": SUPABASE_DB_TABLE,
                "storageMode": SUPABASE_STORAGE_MODE,
                "mirrorToBucket": SUPABASE_MIRROR_TO_BUCKET,
                "pendingLocalSync": len(_refresh_pending_sync_manifest()),
                "provider": "supabase",
                "host": SUPABASE_URL.replace("https://", "").replace("http://", ""),
                "database": overview["database"],
                "bucket": SUPABASE_BUCKET,
                "publicUrl": SUPABASE_PUBLIC_BASE,
                "authMode": auth_state.get("mode", "secret"),
                "canWrite": bool(auth_state.get("canWrite")),
                "secretKeyValid": bool(auth_state.get("secretKeyValid")),
                "warning": auth_state.get("warning"),
                "tables": overview["tables"],
                "collections": overview["counts"],
                "rolesSummary": overview.get("rolesSummary") or {},
                "totalRecords": overview["totalRecords"],
                "latencyMs": latency_ms,
                "maskedUri": get_masked_summary(),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
        except Exception as ov_err:
            err = str(ov_err)
    return jsonify({
        "connected": False,
        "supabaseUrl": SUPABASE_URL,
        "databaseConnected": False,
        "databaseTable": SUPABASE_DB_TABLE,
        "storageMode": SUPABASE_STORAGE_MODE,
        "mirrorToBucket": SUPABASE_MIRROR_TO_BUCKET,
        "pendingLocalSync": len(_refresh_pending_sync_manifest()),
        "provider": "supabase",
        "host": SUPABASE_URL.replace("https://", "").replace("http://", ""),
        "database": f"Supabase ({SUPABASE_BUCKET})",
        "bucket": SUPABASE_BUCKET,
        "publicUrl": SUPABASE_PUBLIC_BASE,
        "authMode": auth_state.get("mode", "disconnected"),
        "canWrite": False,
        "secretKeyValid": False,
        "warning": auth_state.get("warning"),
        "tables": [],
        "collections": {},
        "rolesSummary": {},
        "totalRecords": 0,
        "latencyMs": latency_ms,
        "error": err,
        "maskedUri": get_masked_summary(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


@app.route("/api/db/pipeline", methods=["GET", "POST"])
def api_db_pipeline():
    try:
        if request.method == "GET":
            campaign_id = request.args.get("campaignId", "CMP-004")
            pipelines = load_pipelines(force_refresh=False) or {}
            return jsonify({"success": True, "pipeline": pipelines.get(campaign_id)})

        body = request.get_json(silent=True) or {}
        campaign_id = body.get("campaignId") or "CMP-004"
        doc_to_save = {k: v for k, v in body.items() if k != "_id"}
        doc_to_save["campaignId"] = campaign_id
        doc_to_save["lastUpdated"] = doc_to_save.get("lastUpdated") or datetime.now(timezone.utc).isoformat()
        save_pipeline_doc(campaign_id, doc_to_save)
        return jsonify({"success": True, "id": campaign_id})
    except Exception as err:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(err), "errorType": type(err).__name__}), 500


@app.route("/api/db/proof", methods=["POST"])
def api_db_proof():
    try:
        body = request.get_json(silent=True) or {}
        doc = {k: v for k, v in body.items() if k != "_id"}
        new_id = append_proof(doc)
        return jsonify({"success": True, "id": str(new_id)})
    except Exception as err:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(err), "errorType": type(err).__name__}), 500


@app.route("/api/db/proofs", methods=["GET"])
def api_db_proofs():
    try:
        limit = _safe_int(request.args.get("limit"), 20, min_val=1, max_val=500)
        proofs = load_proofs(force_refresh=False)[:limit]
        return jsonify({"success": True, "proofs": proofs})
    except Exception as err:
        return jsonify({"success": False, "proofs": [], "error": str(err)}), 500


# ---------------------------------------------------------------------------
# Campaign index: one memoised, slimmed, workflow-enriched view of all campaigns
# ---------------------------------------------------------------------------

_CAMPAIGN_SOURCE_PATHS = (
    "records/workspace.json",
    "json_db/workspace.json",
    "json_db/campaigns.json",
    "json_db/board_workflow.json",
    "records/stakeholder_dispatches.json",
    "records/app_state.json",
    "json_db/app_state.json",
    "json_db/brand_creatives.json",
)
_CAMPAIGN_INDEX_LOCK = threading.Lock()
_CAMPAIGN_INDEX: dict[str, Any] = {"key": None, "campaigns": [], "byId": {}, "builtAt": ""}
_CAMPAIGN_SUMMARY_FIELDS = (
    "id", "jobCode", "name", "brand", "location", "channel", "status", "start", "end", "budget",
    "agencyName", "agencyCode", "creative", "creativeUrl", "paid", "stakeholderStatus",
    "stakeholderRoles", "pushedToStakeholdersAt", "createdAt", "updatedAt", "isReal", "workflow",
)


def _source_markers() -> tuple:
    with _CACHE_LOCK:
        return tuple((_JSON_CACHE.get(p) or (0.0, "", None))[1] for p in _CAMPAIGN_SOURCE_PATHS)


def _campaign_sort_key(c: dict) -> str:
    return str(c.get("pushedToStakeholdersAt") or c.get("updatedAt") or c.get("createdAt") or c.get("start") or "")


def _build_workflow_summary(entry: dict | None) -> dict:
    entry = entry if isinstance(entry, dict) else {}
    steps = _as_dict(entry.get("steps"))
    done, pct, current_role, wf_status = _compute_workflow_progress({"steps": steps})
    step_list = []
    for meta in BOARD_PROCESS_SEQUENCE:
        st = _as_dict(steps.get(meta["role"]))
        step_list.append({
            "step": meta["step"],
            "role": meta["role"],
            "label": meta["label"],
            "status": str(st.get("status") or "pending").lower(),
            "hasProof": bool(st.get("space1Image") or st.get("space2Image")),
            "uploadedAt": st.get("uploadedAt"),
            "completedAt": st.get("completedAt"),
            "completedBy": st.get("completedBy"),
        })
    current_label = next((m["label"] for m in BOARD_PROCESS_SEQUENCE if m["role"] == current_role), "Completed" if current_role == "completed" else "")
    return {
        "hasWorkflow": bool(steps),
        "completedSteps": done,
        "totalSteps": len(BOARD_PROCESS_SEQUENCE),
        "progress": pct,
        "currentRole": current_role,
        "currentStage": current_label,
        "status": wf_status,
        "updatedAt": entry.get("updatedAt") or "",
        "steps": step_list,
    }


def build_campaign_index(force_refresh: bool = False) -> dict:
    """Load campaigns + board workflow once, join them, and memoise until the source documents change."""
    with ThreadPoolExecutor(max_workers=2) as ex:
        f_ws = ex.submit(load_workspace, force_refresh)
        f_app = ex.submit(load_app_state, force_refresh)
        ws = f_ws.result() or {}
        app_state = f_app.result() or {}

    key = _source_markers()
    with _CAMPAIGN_INDEX_LOCK:
        if not force_refresh and _CAMPAIGN_INDEX["key"] == key and _CAMPAIGN_INDEX["campaigns"]:
            return _CAMPAIGN_INDEX

    bw_map = _as_dict(app_state.get("boardWorkflow"))
    campaigns = []
    for c in ws.get("campaigns") or []:
        if not isinstance(c, dict) or not c.get("id"):
            continue
        item = _sanitize_campaign_dict(c)
        cid = str(item["id"])
        bw_entry = _as_dict(bw_map.get(cid))
        if item.get("creativeUrl"):
            item["creativeUrl"] = _rewrite_legacy_sb_url(item["creativeUrl"])
        elif bw_entry.get("creativeUrl") or bw_entry.get("brandCreativeUrl"):
            item["creativeUrl"] = _rewrite_legacy_sb_url(bw_entry.get("creativeUrl") or bw_entry.get("brandCreativeUrl"))
        item["isReal"] = _is_real_generated_campaign(item)
        item["workflow"] = _build_workflow_summary(bw_entry)
        campaigns.append(item)
    campaigns.sort(key=_campaign_sort_key, reverse=True)
    campaigns = slim_inline_images(campaigns)

    with _CAMPAIGN_INDEX_LOCK:
        _CAMPAIGN_INDEX.update({
            "key": key,
            "campaigns": campaigns,
            "byId": {str(c["id"]): c for c in campaigns},
            "boardWorkflow": bw_map,
            "builtAt": datetime.now(timezone.utc).isoformat(),
        })
        return _CAMPAIGN_INDEX


def _campaign_matches_role(c: dict, role: str) -> bool:
    roles = [normalize_role(str(r)) for r in (c.get("stakeholderRoles") or [])]
    assigned = _as_dict(c.get("roleAssignments"))
    if not roles and not assigned:
        return True  # no explicit assignment: every stage of the 5-step pipeline participates
    return role in roles or role in {normalize_role(str(k)) for k in assigned.keys()}


def query_campaigns(args) -> dict:
    """Filter / page the campaign index. args is a mapping of query-string parameters."""
    def _arg(name, default=""):
        return str(args.get(name) or default).strip()

    force = _arg("refresh") in ("1", "true", "yes")
    idx = build_campaign_index(force_refresh=force)
    items = list(idx["campaigns"])
    total_all = len(items)

    ids = {x.strip() for x in _arg("id").split(",") if x.strip()}
    if ids:
        items = [c for c in items if str(c.get("id")) in ids]
    if _arg("real") in ("1", "true", "yes"):
        items = [c for c in items if c.get("isReal")]
    role = normalize_role(_arg("role"))
    if role:
        items = [c for c in items if _campaign_matches_role(c, role)]
    stage = _arg("stage").lower()
    if stage:
        stage_role = "completed" if stage == "completed" else normalize_role(stage)
        items = [c for c in items if (c.get("workflow") or {}).get("currentRole") == stage_role]
    status = _arg("status").lower()
    if status:
        items = [
            c for c in items
            if status in (str(c.get("status") or "").lower(), str((c.get("workflow") or {}).get("status") or "").lower())
        ]
    q = _arg("q").lower()
    if q:
        items = [
            c for c in items
            if any(q in str(c.get(f) or "").lower() for f in ("id", "name", "brand", "jobCode", "location", "agencyName"))
        ]

    matched = len(items)
    try:
        offset = max(0, int(_arg("offset", "0")))
    except ValueError:
        offset = 0
    try:
        limit = max(0, min(500, int(_arg("limit", "0"))))
    except ValueError:
        limit = 0
    items = items[offset: offset + limit] if limit else items[offset:]

    if _arg("view").lower() == "summary":
        items = [{k: c.get(k) for k in _CAMPAIGN_SUMMARY_FIELDS if k in c} for c in items]

    auth = get_supabase_auth_state()
    return {
        "success": True,
        "campaigns": items,
        "count": len(items),
        "matched": matched,
        "total": total_all,
        "offset": offset,
        "limit": limit,
        "version": _get_sync_version(),
        "source": {
            "provider": "supabase",
            "storage": "postgres:" + SUPABASE_DB_TABLE if _use_db_table() else "bucket:" + SUPABASE_BUCKET,
            "authMode": auth.get("mode"),
            "canWrite": bool(auth.get("canWrite")),
            "indexBuiltAt": idx.get("builtAt"),
        },
        "warning": auth.get("warning"),
        "fetchedAt": datetime.now(timezone.utc).isoformat(),
    }


def _json_response_with_etag(payload: dict, volatile_keys: tuple = ("fetchedAt",)):
    """jsonify with a content ETag so pollers get a 0-byte 304 when nothing changed."""
    stable = {k: v for k, v in payload.items() if k not in volatile_keys}
    etag = hashlib.sha1(json.dumps(stable, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:32]
    if request.if_none_match and etag in request.if_none_match:
        resp = Response(status=304)
    else:
        resp = jsonify(payload)
    resp.set_etag(etag)
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.route("/api/db/campaigns/<campaign_id>", methods=["GET"])
def api_db_campaign_detail(campaign_id):
    """One campaign with its full 5-stage workflow (proof images as URLs), iBox feed and pipeline."""
    try:
        force = request.args.get("refresh") in ("1", "true", "yes")
        idx = build_campaign_index(force_refresh=force)
        camp = idx["byId"].get(str(campaign_id))
        if not camp:
            return jsonify({"success": False, "error": f"Campaign {campaign_id} not found"}), 404
        bw_entry = _as_dict(_as_dict(idx.get("boardWorkflow")).get(str(campaign_id)))
        with ThreadPoolExecutor(max_workers=2) as ex:
            f_ibox = ex.submit(load_ibox_feeds, False)
            f_pipes = ex.submit(load_pipelines, False)
            ibox = (f_ibox.result() or {}).get(str(campaign_id))
            pipeline = (f_pipes.result() or {}).get(str(campaign_id))
        payload = slim_inline_images({
            "success": True,
            "campaign": camp,
            "workflowSteps": bw_entry.get("steps") or {},
            "ibox": ibox,
            "pipeline": pipeline,
            "version": _get_sync_version(),
            "fetchedAt": datetime.now(timezone.utc).isoformat(),
        })
        return _json_response_with_etag(payload)
    except Exception as err:
        return jsonify({"success": False, "error": str(err)}), 500


@app.route("/api/db/inline-image/<token>", methods=["GET"])
def api_db_inline_image(token):
    """Serve a proof photo that is still stored as base64 inside a JSON document."""
    if token in _INLINE_IMG_OFFLOADED:
        return redirect(_INLINE_IMG_OFFLOADED[token], code=302)
    data_url = _lookup_inline_token(token)
    if not data_url:
        return jsonify({"success": False, "error": "Image not found"}), 404
    m = _INLINE_IMG_RE.match(data_url)
    mime = (m.group(1) if m else "image/jpeg").lower()
    try:
        raw = base64.b64decode(data_url[m.end():] if m else data_url.split(",", 1)[-1])
    except Exception:
        return jsonify({"success": False, "error": "Corrupt image data"}), 500
    resp = Response(raw, mimetype=mime)
    # Token is a content hash, so the bytes behind it never change.
    resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return resp


@app.route("/api/db/maintenance/offload-images", methods=["POST"])
def api_db_offload_inline_images():
    """One-off migration: move base64 photos out of the JSON documents into Supabase Storage."""
    if not _ensure_auth_probed():
        return jsonify({
            "success": False,
            "error": "Supabase secret key is not valid, so nothing can be written.",
            "warning": get_supabase_auth_state().get("warning"),
        }), 409

    def _count(o) -> int:
        if isinstance(o, dict):
            return sum(_count(v) for v in o.values())
        if isinstance(o, list):
            return sum(_count(v) for v in o)
        return 1 if _is_inline_image(o) else 0

    report = {}
    with _LOCK:
        for path in _CAMPAIGN_SOURCE_PATHS + ("records/board_signals.json", "json_db/board_signals.json"):
            doc = read_bucket_json(path, default=None, force_refresh=True)
            n = _count(doc)
            if not n:
                continue
            write_bucket_json(path, doc)  # _prepare_payload_for_write uploads + swaps in Storage URLs
            remaining = _count(read_bucket_json(path, default=None, force_refresh=True))
            report[path] = {"inlineImagesBefore": n, "inlineImagesAfter": remaining}
    invalidate_supabase_cache(reason="offload_inline_images")
    return jsonify({"success": True, "documents": report})


@app.route("/api/db/campaigns", methods=["GET", "POST"])
@app.route("/api/db/campaign", methods=["POST"])
def api_db_campaigns():
    try:
        if request.method == "GET":
            # Filters: id=A,B  role=printer  stage=installer|completed  status=live  q=text
            #          real=1  limit=20  offset=0  view=summary  refresh=1
            return _json_response_with_etag(query_campaigns(request.args))

        body = request.get_json(silent=True)
        if isinstance(body, dict) and (isinstance(body.get("campaign"), dict) or body.get("id")):
            raw_camp = body.get("campaign")
            camp_obj = raw_camp if isinstance(raw_camp, dict) else body
            raw_agency = body.get("agency")
            res = save_campaign_record(
                camp_obj,
                agency=raw_agency if isinstance(raw_agency, dict) else None,
                creative_data_url=body.get("creativeDataUrl"),
                creative_file_name=body.get("creativeFileName"),
            )
            return jsonify(res)

        incoming = body if isinstance(body, list) else ([body] if body else [])
        ws = load_workspace(force_refresh=True)
        by_id = {str(c["id"]): c for c in (ws.get("campaigns") or []) if isinstance(c, dict) and c.get("id")}
        for c in incoming:
            if isinstance(c, dict) and c.get("id"):
                clean_c = _sanitize_campaign_dict(c)
                by_id[str(clean_c["id"])] = clean_c
        ws["campaigns"] = list(by_id.values())
        ws["lastUpdated"] = datetime.now(timezone.utc).isoformat()
        save_workspace_payload({"campaigns": ws["campaigns"], "lastUpdated": ws["lastUpdated"]})
        return jsonify({"success": True, "count": len(incoming)})
    except Exception as err:
        return jsonify({"success": False, "error": str(err)}), 500


@app.route("/api/db/workflow-event", methods=["POST"])
@app.route("/api/db/event", methods=["POST"])
def api_db_workflow_event():
    try:
        body = request.get_json(silent=True) or {}
        doc = {k: v for k, v in body.items() if k != "_id"}
        new_id = append_workflow_event(doc)
        return jsonify({"success": True, "id": str(new_id)})
    except Exception as err:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(err), "errorType": type(err).__name__}), 500


@app.route("/api/db/workflow-events", methods=["GET"])
@app.route("/api/db/events", methods=["GET"])
def api_db_workflow_events():
    try:
        limit = _safe_int(request.args.get("limit"), 50, min_val=1, max_val=500)
        events = load_workflow_events(force_refresh=False)[:limit]
        return jsonify({"success": True, "events": events})
    except Exception as err:
        return jsonify({"success": False, "events": [], "error": str(err)}), 500


@app.route("/api/db/config", methods=["POST"])
def api_db_config():
    return jsonify({
        "success": True,
        "provider": "supabase",
        "database": f"Supabase ({SUPABASE_BUCKET})",
        "bucket": SUPABASE_BUCKET,
    })


@app.route("/api/db/workspace", methods=["POST"])
def api_db_workspace():
    try:
        body = request.get_json(silent=True) or {}
        ws, counts = save_workspace_payload(body)
        if "cart" in body:
            update_app_state_kv({"cart": body.get("cart") or {}, "workspace_meta": {"lastUpdated": ws["lastUpdated"]}})
        return jsonify({"success": True, "counts": counts, "lastUpdated": ws["lastUpdated"]})
    except Exception as err:
        return jsonify({"success": False, "error": str(err)}), 500


@app.route("/api/db/stakeholder/<role>", methods=["GET", "POST"])
def api_db_stakeholder(role):
    safe_role = normalize_role(role)
    if not safe_role:
        return jsonify({"success": False, "error": "Invalid stakeholder role"}), 400
    try:
        if request.method == "GET":
            sdoc = load_stakeholder(safe_role, force_refresh=False) or {}
            return jsonify({
                "success": True,
                "role": safe_role,
                "profile": sdoc.get("profile"),
                "jobs": sdoc.get("jobs"),
            })
        body = request.get_json(silent=True) or {}
        save_stakeholder(safe_role, body)
        return jsonify({"success": True, "role": safe_role})
    except Exception as err:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(err), "errorType": type(err).__name__}), 500


@app.route("/api/db/board-signals", methods=["GET", "POST"])
def api_db_board_signals():
    try:
        if request.method == "GET":
            sigs = load_board_signals(force_refresh=False)
            return jsonify({"success": True, "signals": sigs.get("all") or {}, "byRole": sigs.get("byRole") or {}})

        body = request.get_json(silent=True) or {}
        role = body.get("role")
        payload = body.get("payload")
        all_signals = body.get("allSignals")
        save_board_signals(role, payload, all_signals)
        try:
            append_workflow_event({
                "eventType": "BOARD_SIGNAL_PUSHED",
                "role": role or "all",
                "details": {"role": role or "all"},
            })
        except Exception:
            pass
        return jsonify({"success": True})
    except Exception as err:
        return jsonify({"success": False, "error": str(err)}), 500


@app.route("/api/db/kv/<key>", methods=["GET"])
def api_db_kv_get(key):
    try:
        app_state = load_app_state(force_refresh=False) or {}
        return jsonify({"success": True, "key": key, "value": app_state.get(key)})
    except Exception as err:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(err), "errorType": type(err).__name__}), 500


@app.route("/api/db/kv", methods=["POST"])
def api_db_kv_set():
    try:
        body = request.get_json(silent=True) or {}
        if isinstance(body.get("items"), dict):
            update_app_state_kv(body["items"])
            return jsonify({"success": True, "count": len(body["items"])})
        key = (body.get("key") or "").strip()
        if not key:
            return jsonify({"success": False, "error": "key required"}), 400
        update_app_state_kv({key: body.get("value")})
        return jsonify({"success": True, "key": key})
    except Exception as err:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(err), "errorType": type(err).__name__}), 500


_FAST_STATE_EXTRA_PATHS = (
    "json_db/workspace.json",
    "json_db/app_state.json",
    "records/board_signals.json",
    "json_db/ibox_feeds.json",
    "records/pipelines.json",
    "json_db/pipelines.json",
)


def _revalidate_hot_paths(extra_paths: list[str] | None = None) -> tuple[bool, int]:
    """Revalidate hot TAARAA OS Main files in parallel via ETag If-None-Match (0 bytes when unchanged)."""
    before = _get_sync_version()
    paths = list(_HOT_WATCH_PATHS)
    for ep in (extra_paths or []):
        if ep and ep not in paths:
            paths.append(ep)
    spec = {p: (p, {}) for p in paths}
    try:
        _parallel_read_json(spec, force_refresh=True)
    except Exception:
        pass
    after = _get_sync_version()
    return (after != before), after


def _supabase_watcher_loop():
    while True:
        try:
            time.sleep(1.8)
            with _SYNC_LOCK:
                has_subs = bool(_SSE_SUBSCRIBERS)
            if not has_subs:
                continue
            _revalidate_hot_paths()
        except Exception:
            time.sleep(2.5)


def _ensure_watcher_started():
    global _WATCHER_STARTED
    if _IS_SERVERLESS or _WATCHER_STARTED:
        return
    with _SYNC_LOCK:
        if _WATCHER_STARTED:
            return
        _WATCHER_STARTED = True
        threading.Thread(target=_supabase_watcher_loop, daemon=True, name="taaraa-supabase-watcher").start()


def load_fast_db_state(role: str = "", campaign_id: str = "CMP-004", since_version: int = 0) -> dict:
    """Ultra-fast delta sync reading only hot TAARAA OS Main + active role records via ETag 304 caching."""
    safe_role = normalize_role(role) if role else ""
    # Revalidate everything this response needs in ONE parallel/batched round so the
    # loaders below are served from the warm cache instead of re-fetching.
    extra = list(_FAST_STATE_EXTRA_PATHS)
    if safe_role:
        extra += [
            f"records/stakeholders/{safe_role}.json",
            f"json_db/stakeholders/{safe_role}/jobs.json",
            f"json_db/stakeholders/{safe_role}/profile.json",
        ]
    changed, current_ver = _revalidate_hot_paths(extra_paths=extra)
    if since_version and since_version == current_ver and not changed:
        return {
            "success": True,
            "changed": False,
            "version": current_ver,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }

    # Fetch remaining collections in parallel (hot files already warm in _JSON_CACHE!)
    with ThreadPoolExecutor(max_workers=6) as ex:
        f_ws = ex.submit(load_workspace, False)
        f_app = ex.submit(load_app_state, False)
        f_sigs = ex.submit(load_board_signals, False)
        f_ibox = ex.submit(load_ibox_feeds, False)
        f_pipes = ex.submit(load_pipelines, False)
        f_role = ex.submit(load_stakeholder, safe_role, False) if safe_role else None

        ws = f_ws.result()
        app_state = f_app.result()
        board_sigs = f_sigs.result()
        ibox_feeds = f_ibox.result()
        pipelines = f_pipes.result()
        sdoc = f_role.result() if f_role else {}

    st_profiles: dict[str, Any] = {}
    st_jobs: dict[str, Any] = {}
    if safe_role and isinstance(sdoc, dict):
        if isinstance(sdoc.get("profile"), dict) and sdoc["profile"]:
            st_profiles[safe_role] = sdoc["profile"]
        if isinstance(sdoc.get("jobs"), dict) and sdoc["jobs"]:
            st_jobs[safe_role] = sdoc["jobs"]

    data_models = build_supabase_data_models(ws, app_state=app_state, ibox_feeds=ibox_feeds)
    ws["campaigns"] = data_models["campaigns"]
    ws["assets"] = data_models["assets"]
    ws["brands"] = data_models["brands"]
    ws["partners"] = data_models["partners"]
    ws["orders"] = data_models["orders"]

    has_workspace = bool(
        ws.get("agency")
        or ws.get("brands")
        or ws.get("campaigns")
        or ws.get("partners")
        or ws.get("assets")
        or ws.get("orders")
    )
    return slim_inline_images({
        "success": True,
        "changed": True,
        "version": current_ver,
        "hasWorkspace": has_workspace,
        "workspace": ws if has_workspace else {},
        "dataModels": data_models,
        "pipeline": pipelines.get(campaign_id),
        "stakeholderProfiles": st_profiles,
        "stakeholderJobs": st_jobs,
        "boardSignals": {
            "all": board_sigs.get("all") or {},
            "byRole": board_sigs.get("byRole") or {},
        },
        "iboxFeeds": ibox_feeds,
        "appState": {
            "boardWorkflow": app_state.get("boardWorkflow") or {},
            "brandCreativesMap": app_state.get("brandCreativesMap") or {},
        },
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


def ingest_main_os_push(body: dict) -> dict:
    """Direct high-speed ingest endpoint for pushes from TAARAA OS Main Software."""
    payload = body if isinstance(body, dict) else {}
    now_iso = datetime.now(timezone.utc).isoformat()
    summary: dict = {"ingestedAt": now_iso}
    with _LOCK:
        # Clear stale hot cache so merge starts from fresh state
        invalidate_supabase_cache(list(_HOT_WATCH_PATHS), reason="main_push_start")

        # 1. Single campaign push (with optional brand creative)
        if isinstance(payload.get("campaign"), dict) or (payload.get("id") and payload.get("name")):
            raw_camp = payload.get("campaign")
            camp_obj = raw_camp if isinstance(raw_camp, dict) else payload
            raw_agency = payload.get("agency")
            res = save_campaign_record(
                camp_obj,
                agency=raw_agency if isinstance(raw_agency, dict) else None,
                creative_data_url=payload.get("creativeDataUrl"),
                creative_file_name=payload.get("creativeFileName"),
            )
            summary["campaign"] = res

        # 2. Full or partial workspace / campaigns list push
        ws_in_raw = payload.get("workspace")
        camps_in = payload.get("campaigns")
        if isinstance(ws_in_raw, dict) or isinstance(camps_in, list):
            ws_in = dict(ws_in_raw) if isinstance(ws_in_raw, dict) else {}
            if isinstance(camps_in, list):
                ws_in["campaigns"] = camps_in
            ag_in = payload.get("agency")
            if isinstance(ag_in, dict):
                ws_in["agency"] = ag_in
            ws_out, counts = save_workspace_payload(ws_in)
            summary["workspaceCounts"] = counts
            summary["campaignsTotal"] = len(ws_out.get("campaigns") or [])

        # 3. Board workflow / creatives / signals / pipeline updates
        kv_updates: dict[str, Any] = {}
        bw_in = payload.get("boardWorkflow")
        if isinstance(bw_in, dict):
            kv_updates["boardWorkflow"] = bw_in
        cr_in = payload.get("brandCreativesMap")
        if isinstance(cr_in, dict):
            kv_updates["brandCreativesMap"] = cr_in
        app_in = payload.get("appState")
        if isinstance(app_in, dict):
            kv_updates.update(app_in)
        if kv_updates:
            update_app_state_kv(kv_updates)
            summary["appStateUpdated"] = list(kv_updates.keys())

        bs_in = payload.get("boardSignals")
        if isinstance(bs_in, dict):
            save_board_signals(bs_in.get("role") or "all", bs_in.get("payload"), bs_in.get("allSignals") or bs_in.get("all"))
            summary["boardSignalsUpdated"] = True

        pipe_in = payload.get("pipeline")
        if isinstance(pipe_in, dict) and pipe_in.get("campaignId"):
            save_pipeline_doc(pipe_in["campaignId"], pipe_in)
            summary["pipelineUpdated"] = pipe_in["campaignId"]

        ver = _bump_sync_version("main_os_push", {"summary": list(summary.keys())})
        summary["version"] = ver
        summary["success"] = True
        return summary


@app.route("/api/db/state", methods=["GET"])
def api_db_state():
    try:
        campaign_id = request.args.get("campaignId", "CMP-004")
        result = load_full_db_state(campaign_id)
        result["version"] = _get_sync_version()
        return jsonify(slim_inline_images(result))
    except Exception as err:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(err), "errorType": type(err).__name__}), 500


@app.route("/api/db/models", methods=["GET"])
def api_db_models():
    """Fetch all structured real data models (Campaigns, Assets, Brands, Partners, Agency, Orders) directly from Supabase."""
    try:
        force = request.args.get("refresh") == "1"
        with ThreadPoolExecutor(max_workers=3) as ex:
            f_ws = ex.submit(load_workspace, force)
            f_app = ex.submit(load_app_state, force)
            f_ibox = ex.submit(load_ibox_feeds, force)
            ws = f_ws.result() or {}
            app_state = f_app.result() or {}
            ibox_feeds = f_ibox.result() or {}
        models = build_supabase_data_models(ws, app_state=app_state, ibox_feeds=ibox_feeds)
        return jsonify({
            "success": True,
            "provider": "supabase",
            "bucket": SUPABASE_BUCKET,
            "version": _get_sync_version(),
            "models": slim_inline_images(models),
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
    except Exception as err:
        return jsonify({"success": False, "error": str(err)}), 500


@app.route("/api/db/fast-state", methods=["GET"])
def api_db_fast_state():
    try:
        role = (request.args.get("role") or "").strip()
        campaign_id = request.args.get("campaignId", "CMP-004")
        try:
            since = int(request.args.get("since") or 0)
        except Exception:
            since = 0
        return jsonify(load_fast_db_state(role=role, campaign_id=campaign_id, since_version=since))
    except Exception as err:
        return jsonify({"success": False, "error": str(err)}), 500


@app.route("/api/ingest/main-push", methods=["POST"])
@app.route("/api/sync/push", methods=["POST"])
def api_ingest_main_push():
    try:
        body = request.get_json(silent=True) or {}
        return jsonify(ingest_main_os_push(body))
    except Exception as err:
        return jsonify({"success": False, "error": str(err)}), 500


@app.route("/api/db/invalidate", methods=["GET", "POST"])
def api_db_invalidate():
    try:
        body = request.get_json(silent=True) or {}
        raw_paths = body.get("paths")
        paths = raw_paths if isinstance(raw_paths, list) else None
        _refresh_pending_sync_manifest()
        ver = invalidate_supabase_cache(paths=paths, reason="external_invalidate")
        if not _IS_SERVERLESS:
            threading.Thread(target=_revalidate_hot_paths, daemon=True).start()
        return jsonify({"success": True, "version": ver})
    except Exception as err:
        return jsonify({"success": False, "error": str(err)}), 500


@app.route("/api/db/sync-pending", methods=["POST"])
def api_db_sync_pending():
    try:
        return jsonify(sync_pending_local_documents())
    except Exception as err:
        return jsonify({"success": False, "error": str(err)}), 500


@app.route("/api/db/stream", methods=["GET"])
def api_db_stream():
    if _IS_SERVERLESS:
        init_payload = json.dumps({"version": _get_sync_version(), "mode": "poll"})
        return Response(f"event: sync\ndata: {init_payload}\n\n", mimetype="text/event-stream")

    _ensure_watcher_started()
    q: queue.Queue = queue.Queue(maxsize=32)
    with _SYNC_LOCK:
        _SSE_SUBSCRIBERS.add(q)

    def _gen():
        try:
            init_data = json.dumps({"version": _get_sync_version(), "reason": "connected", "ts": datetime.now(timezone.utc).isoformat()})
            yield f"event: sync\ndata: {init_data}\n\n"
            while True:
                try:
                    evt = q.get(timeout=15)
                    yield f"event: sync\ndata: {json.dumps(evt)}\n\n"
                except queue.Empty:
                    yield ": keepalive\n\n"
        finally:
            with _SYNC_LOCK:
                _SSE_SUBSCRIBERS.discard(q)

    return Response(
        stream_with_context(_gen()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.route("/api/db/sync-all", methods=["POST"])
def api_db_sync_all():
    try:
        body = request.get_json(silent=True) or {}
        result = sync_all_state(body)
        return jsonify({
            "success": True,
            "synced": result.get("counts") or {},
            "boardWorkflowCount": result.get("boardWorkflowCount", 0),
            "campaignsCount": result.get("campaignsCount", 0),
        })
    except Exception as err:
        return jsonify({"success": False, "error": str(err)}), 500


@app.route("/api/db/overview", methods=["GET"])
def api_db_overview():
    try:
        overview = get_db_overview()
        return jsonify({"success": True, **overview})
    except Exception as err:
        return jsonify({"success": False, "error": str(err)}), 500


@app.route("/api/db/agencies", methods=["GET"])
def api_db_agencies():
    try:
        ws = load_workspace(force_refresh=False)
        accs = _load_agency_accounts(force_refresh=False)
        reg = _tid.rebuild_identity_registry(
            agency_accounts=accs,
            workspace_agencies=ws.get("agencies") if isinstance(ws.get("agencies"), list) else [],
            stakeholder_users=load_stakeholder_users(force_refresh=False),
            campaigns=ws.get("campaigns") if isinstance(ws.get("campaigns"), list) else [],
            qr_logs=_load_qr_activation_logs(force_refresh=False),
        )
        agencies = list((reg.get("agencies") or {}).values())
        return jsonify({"success": True, "count": len(agencies), "agencies": agencies})
    except Exception as err:
        return jsonify({"success": False, "agencies": [], "error": str(err)}), 500


@app.route("/api/db/identity-links", methods=["GET"])
def api_db_identity_links():
    try:
        ws = load_workspace(force_refresh=False)
        reg = _tid.rebuild_identity_registry(
            agency_accounts=_load_agency_accounts(force_refresh=False),
            workspace_agencies=ws.get("agencies") if isinstance(ws.get("agencies"), list) else [],
            stakeholder_users=load_stakeholder_users(force_refresh=False),
            campaigns=ws.get("campaigns") if isinstance(ws.get("campaigns"), list) else [],
            qr_logs=_load_qr_activation_logs(force_refresh=False),
        )
        cid = _tid.normalize_id(request.args.get("campaignId") or "")
        if cid:
            return jsonify({"success": True, "campaignId": cid, "link": (reg.get("campaigns") or {}).get(cid), "registry": reg})
        return jsonify({"success": True, "registry": reg})
    except Exception as err:
        return jsonify({"success": False, "error": str(err)}), 500


@app.route("/api/auth/next-stakeholder-id", methods=["GET"])
def api_auth_next_stakeholder_id():
    role = normalize_role(request.args.get("role") or "printer") or "printer"
    taken = {
        _tid.normalize_id(u.get("stakeholderId") or u.get("nizamId") or "")
        for u in load_stakeholder_users(force_refresh=False)
        if isinstance(u, dict)
    }
    sid = _tid.generate_stakeholder_id(role, taken)
    return jsonify({"success": True, "role": role, "stakeholderId": sid})


@app.route("/api/auth/check-stakeholder-id", methods=["GET"])
def api_auth_check_stakeholder_id():
    raw_id = request.args.get("id") or request.args.get("stakeholderId") or ""
    clean_id = _normalize_stakeholder_id(raw_id)
    if not clean_id:
        return jsonify({"success": False, "available": False, "error": "Stakeholder ID is required"}), 400
    taken = is_stakeholder_id_taken(clean_id)
    return jsonify({
        "success": True,
        "stakeholderId": clean_id,
        "available": not taken,
        "duplicate": taken,
    })


@app.route("/api/auth/register", methods=["POST"])
def api_auth_register():
    body = request.get_json(silent=True) or {}
    email = (body.get("email") or "").strip().lower()
    password = str(body.get("password") or "")
    role = normalize_role(body.get("role") or "printer") or "printer"
    label = (body.get("label") or ROLE_TITLES.get(role) or role.title()).strip()
    profile_obj = _as_dict(body.get("profile"))
    stakeholder_id = _normalize_stakeholder_id(
        body.get("stakeholderId") or profile_obj.get("stakeholderId") or profile_obj.get("nizamId") or ""
    )
    agency_id = _tid.normalize_id(body.get("agencyId") or profile_obj.get("agencyId") or body.get("agencyCode") or "")
    agency_name = str(body.get("agencyName") or profile_obj.get("agencyName") or "").strip()
    if not email or len(password) < 4:
        return jsonify({"success": False, "error": "Valid email and password (min 4 chars) are required"}), 400
    if role == "proof-runner":
        v_type = str(body.get("vehicleType") or profile_obj.get("vehicleType") or "").strip()
        v_name = str(body.get("vehicleName") or profile_obj.get("vehicleName") or "").strip()
        v_num = str(body.get("vehicleNumber") or profile_obj.get("vehicleNumber") or "").strip().upper()
        dl_num = str(body.get("dlNumber") or profile_obj.get("dlNumber") or "").strip().upper()
        dl_url = str(body.get("dlImageUrl") or profile_obj.get("dlImageUrl") or "").strip()
        dl_name = str(body.get("dlImageName") or profile_obj.get("dlImageName") or "").strip()
        dl_key = str(body.get("dlImageObjectKey") or profile_obj.get("dlImageObjectKey") or "").strip()
        dl_is_sb = bool(body.get("dlImageIsSupabase") if "dlImageIsSupabase" in body else profile_obj.get("dlImageIsSupabase"))
        if not v_type:
            return jsonify({"success": False, "error": "Please select your vehicle type."}), 400
        if not v_name:
            return jsonify({"success": False, "error": "Please enter your vehicle name / model."}), 400
        if not dl_num:
            return jsonify({"success": False, "error": "Please enter your Driving Licence (DL) number."}), 400
        if not dl_url:
            return jsonify({"success": False, "error": "Please upload your Driving Licence image."}), 400
        profile_obj["vehicleType"] = v_type
        profile_obj["vehicleName"] = v_name
        profile_obj["vehicleNumber"] = v_num
        profile_obj["dlNumber"] = dl_num
        profile_obj["dlImageUrl"] = dl_url
        profile_obj["dlImageName"] = dl_name
        profile_obj["dlImageObjectKey"] = dl_key
        profile_obj["dlImageIsSupabase"] = dl_is_sb
    existing_all = load_stakeholder_users(force_refresh=True)
    if any(str(u.get("email") or "").strip().lower() == email for u in existing_all if isinstance(u, dict)):
        return jsonify({"success": False, "error": "An account with this email is already registered. Please sign in instead."}), 409
    if stakeholder_id and is_stakeholder_id_taken(stakeholder_id, exclude_email=email):
        stakeholder_id = ""  # Auto-regenerate a unique permanent Stakeholder ID
    user, persisted, err_msg = register_stakeholder_user(
        email,
        password,
        role,
        label,
        profile_obj,
        stakeholder_id=stakeholder_id,
        agency_id=agency_id,
        agency_name=agency_name,
    )
    final_sid = user.get("stakeholderId") or stakeholder_id
    return jsonify({
        "success": True,
        "requiresSignIn": True,
        "stakeholderId": final_sid,
        "agencyId": user.get("agencyId") or "",
        "user": user,
        "profile": profile_obj,
        "persistedToSupabase": persisted,
        **({"supabaseWarning": err_msg} if err_msg else {}),
    })


@app.route("/api/auth/signin", methods=["POST"])
def api_auth_signin():
    body = request.get_json(silent=True) or {}
    email = (body.get("email") or "").strip().lower()
    password = str(body.get("password") or "")
    if not email or not password:
        return jsonify({"success": False, "error": "Email and password are required"}), 400
    user, reason = authenticate_stakeholder_user(email, password)
    if not user:
        msg = (
            "Incorrect password for this registered email. Please try again."
            if reason == "INVALID_PASSWORD"
            else "No registered account found for this email. Please register first."
        )
        return jsonify({"success": False, "code": reason, "error": msg}), 401
    role = normalize_role(user.get("role") or "printer") or "printer"
    user = {
        **user,
        "role": role,
        "label": ROLE_TITLES.get(role, user.get("label") or role.title()),
        "target": f"/portal/{role}",
    }
    session["authenticated"] = True
    session["email"] = user.get("email") or email
    session["role"] = role
    session["label"] = user.get("label") or role.title()
    session["stakeholderId"] = user.get("stakeholderId") or user.get("nizamId") or ""
    profile_data = None
    try:
        sdoc = load_stakeholder(role, force_refresh=False)
        profile_data = sdoc.get("profile")
    except Exception:
        pass
    try:
        append_workflow_event({
            "eventType": "USER_SIGNED_IN",
            "role": role,
            "details": {"email": user.get("email"), "target": user.get("target")},
        })
    except Exception:
        pass
    return jsonify({"success": True, "user": user, "profile": profile_data})


@app.route("/api/auth/signout", methods=["POST"])
def api_auth_signout():
    body = request.get_json(silent=True) or {}
    role = normalize_role(body.get("role") or session.get("role") or "") or None
    email = (body.get("email") or session.get("email") or "").strip().lower()
    session.clear()
    try:
        append_workflow_event({
            "eventType": "USER_SIGNED_OUT",
            "role": role,
            "details": {"email": email},
        })
    except Exception:
        pass
    return jsonify({"success": True})


@app.route("/api/db/stakeholder-users", methods=["GET"])
def api_db_stakeholder_users():
    try:
        users = [_sanitize_user_record(u) for u in load_stakeholder_users(force_refresh=False)]
        return jsonify({"success": True, "count": len(users), "users": users})
    except Exception as err:
        return jsonify({"success": False, "count": 0, "users": [], "error": str(err)}), 500


@app.route("/api/db/wallet-transactions", methods=["GET", "POST"])
def api_db_wallet_transactions():
    try:
        if request.method == "GET":
            role = normalize_role(request.args.get("role") or "")
            limit = _safe_int(request.args.get("limit"), 50, min_val=1, max_val=500)
            rows = load_wallet_transactions(force_refresh=False)
            if role:
                rows = [r for r in rows if normalize_role(r.get("role") or "") == role]
            return jsonify({"success": True, "transactions": rows[:limit]})
        body = request.get_json(silent=True) or {}
        tx = record_wallet_transaction(
            role=body.get("role") or "printer",
            tx_type=body.get("type") or "credit",
            amount=_safe_float(body.get("amount"), 0.0),
            note=body.get("note") or "",
            job_code=body.get("jobCode") or "",
            balance_after=body.get("balanceAfter"),
        )
        return jsonify({"success": True, "transaction": tx})
    except Exception as err:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(err), "errorType": type(err).__name__}), 500


@app.route("/api/db/issue-reports", methods=["GET", "POST"])
def api_db_issue_reports():
    try:
        if request.method == "GET":
            role = normalize_role(request.args.get("role") or "")
            limit = _safe_int(request.args.get("limit"), 50, min_val=1, max_val=500)
            rows = load_issue_reports(force_refresh=False)
            if role:
                rows = [r for r in rows if normalize_role(r.get("role") or "") == role]
            return jsonify({"success": True, "issues": rows[:limit]})
        body = request.get_json(silent=True) or {}
        issue = record_issue_report(body.get("role") or "proof-runner", body)
        return jsonify({"success": True, "issue": issue})
    except Exception as err:
        return jsonify({"success": False, "error": str(err)}), 500


@app.route("/api/interconnect/matrix", methods=["GET"])
def api_interconnect_matrix():
    try:
        limit_events = _safe_int(request.args.get("limitEvents"), 25, min_val=1, max_val=200)
        return jsonify(slim_inline_images(build_interconnect_matrix(limit_events=limit_events)))
    except Exception as err:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(err), "errorType": type(err).__name__}), 500


@app.route("/api/interconnect/campaign/<campaign_id>", methods=["GET"])
def api_interconnect_campaign(campaign_id):
    try:
        matrix = build_interconnect_matrix(limit_events=15)
        match = next((c for c in matrix.get("campaigns") or [] if c.get("campaignId") == campaign_id), None)
        if not match:
            return jsonify({"success": False, "error": "Campaign not found"}), 404
        return jsonify(slim_inline_images({"success": True, "campaign": match, "sequence": matrix.get("sequence")}))
    except Exception as err:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(err), "errorType": type(err).__name__}), 500


@app.route("/api/interconnect/complete-step", methods=["POST"])
def api_interconnect_complete_step():
    try:
        body = request.get_json(silent=True) or {}
        role = body.get("role") or ""
        campaign_id = body.get("campaignId") or ""
        res = complete_module_step_interconnect(campaign_id, role, body)
        return jsonify(res)
    except ValueError as verr:
        return jsonify({"success": False, "error": str(verr)}), 400
    except Exception as err:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(err), "errorType": type(err).__name__}), 500


@app.route("/api/interconnect/handoff", methods=["POST"])
def api_interconnect_handoff():
    try:
        body = request.get_json(silent=True) or {}
        res = dispatch_module_handoff(
            campaign_id=body.get("campaignId") or "",
            from_role=body.get("fromRole") or body.get("role") or "",
            to_role=body.get("toRole") or "",
            details=body,
        )
        return jsonify(res)
    except ValueError as verr:
        return jsonify({"success": False, "error": str(verr)}), 400
    except Exception as err:
        import traceback
        traceback.print_exc()
        return jsonify({"success": False, "error": str(err), "errorType": type(err).__name__}), 500


def approve_stakeholder_job_in_supabase(campaign_id: str, role: str, details: dict | None = None) -> dict:
    """Persist stakeholder job approval back to Supabase board_workflow, workspace, campaigns & stakeholder records."""
    safe_role = normalize_role(role)
    if not safe_role:
        raise ValueError("Invalid stakeholder role")
    det = details if isinstance(details, dict) else {}
    cid = (campaign_id or det.get("campaignId") or "").strip()
    if not cid:
        raise ValueError("campaignId is required")
    now_iso = datetime.now(timezone.utc).isoformat()
    approved_by = (det.get("approvedBy") or det.get("businessName") or safe_role.title()).strip()
    job_id = (det.get("jobId") or f"exchange-{cid}").strip()
    job_code = (det.get("jobCode") or f"JOB-{cid}").strip()

    with _LOCK:
        ws = load_workspace(force_refresh=True)
        app_state = load_app_state(force_refresh=True)
        bw_map = dict(app_state.get("boardWorkflow") or {})
        camps = list(ws.get("campaigns") or [])
        matched = next((c for c in camps if isinstance(c, dict) and str(c.get("id")) == cid), None)
        if matched:
            bw_map = ensure_workflow_entries_for_campaigns(bw_map, [matched], ws.get("agency"))
        entry: dict[str, Any] = dict(_as_dict(bw_map.get(cid), {"campaignId": cid, "jobCode": job_code, "steps": _build_empty_board_steps()}))
        steps = dict(_as_dict(entry.get("steps"), _build_empty_board_steps()))
        st = dict(_as_dict(steps.get(safe_role)))
        cur_status = str(st.get("status") or "pending").lower()
        if cur_status not in ("completed", "dispatched"):
            st["status"] = "in_progress"
        st["diyActive"] = cur_status != "completed"
        st["approved"] = True
        st["approvedBy"] = approved_by
        st["approvedAt"] = now_iso
        st["startedBy"] = approved_by
        st["startedAt"] = now_iso
        steps[safe_role] = st
        approvals = _as_dict(entry.get("stakeholderApprovals"))
        approvals[safe_role] = {"approved": True, "approvedBy": approved_by, "approvedAt": now_iso, "jobId": job_id}
        entry["steps"] = steps
        entry["activeRole"] = safe_role
        entry["stakeholderApprovals"] = approvals
        entry["updatedAt"] = now_iso
        bw_map[cid] = entry
        app_state["boardWorkflow"] = bw_map

        # Mirror approval onto matching campaign in workspace & campaigns.json
        for idx, c in enumerate(camps):
            if isinstance(c, dict) and str(c.get("id")) == cid:
                c_approvals = dict(_as_dict(c.get("stakeholderApprovals")))
                c_approvals[safe_role] = {"approved": True, "approvedBy": approved_by, "approvedAt": now_iso}
                camps[idx] = {**c, "stakeholderApprovals": c_approvals, "activeModule": safe_role, "updatedAt": now_iso}
                break
        ws["campaigns"] = camps
        ws["lastUpdated"] = now_iso

        # Persist acceptedAgencyJobIds & onProcessAgencyJobIds on the stakeholder record
        sdoc = load_stakeholder(safe_role, force_refresh=True)
        s_jobs = dict(_as_dict(sdoc.get("jobs")))
        accepted_map = dict(_as_dict(s_jobs.get("acceptedAgencyJobIds")))
        accepted_map[job_id] = True
        s_jobs["acceptedAgencyJobIds"] = accepted_map
        on_proc_map = dict(_as_dict(s_jobs.get("onProcessAgencyJobIds")))
        on_proc_map[job_id] = True
        s_jobs["onProcessAgencyJobIds"] = on_proc_map
        sdoc["role"] = safe_role
        sdoc["jobs"] = s_jobs
        sdoc["updatedAt"] = now_iso

        # Mirror live On Process signal into board_signals.json
        cur_sigs = load_board_signals(force_refresh=True)
        by_role_sig = dict(cur_sigs.get("byRole") or {})
        existing_sig = dict(_as_dict(by_role_sig.get(safe_role)))
        live_sig = {
            **existing_sig,
            "boardId": existing_sig.get("boardId") or BOARD_ID,
            "role": safe_role,
            "campaignId": cid,
            "campaignName": entry.get("campaignName") or det.get("campaignName") or cid,
            "brandName": entry.get("brandName") or det.get("brandName") or "",
            "jobCode": job_code,
            "status": "in_progress" if cur_status != "completed" else "completed",
            "triggeredBy": approved_by,
            "updatedAt": now_iso,
        }
        by_role_sig[safe_role] = live_sig
        all_sig = dict(cur_sigs.get("all") or {})
        all_sig["boardId"] = all_sig.get("boardId") or BOARD_ID
        all_sig["lastUpdated"] = now_iso
        all_sig["byRole"] = by_role_sig
        save_board_signals(safe_role, live_sig, all_sig)

        _parallel_write_json([
            ("json_db/board_workflow.json", bw_map),
            ("records/app_state.json", app_state),
            ("json_db/app_state.json", app_state),
            ("records/workspace.json", ws),
            ("json_db/workspace.json", ws),
            ("json_db/campaigns.json", camps),
            (f"records/stakeholders/{safe_role}.json", sdoc),
            (f"json_db/stakeholders/{safe_role}/jobs.json", s_jobs),
        ])
        try:
            append_workflow_event({
                "eventType": "STAKEHOLDER_JOB_APPROVED",
                "role": safe_role,
                "campaignId": cid,
                "jobCode": job_code,
                "brand": entry.get("brandName") or "",
                "details": {"approvedBy": approved_by, "jobId": job_id, "campaignName": entry.get("campaignName") or cid},
            })
        except Exception:
            pass
        _bump_sync_version(f"diy_started:{safe_role}:{cid}")
        _trigger_board_hub({
            "action": "started",
            "role": safe_role,
            "campaignId": cid,
            "jobCode": job_code,
            "campaignName": entry.get("campaignName") or det.get("campaignName") or cid,
            "brandName": entry.get("brandName") or det.get("brandName") or "",
            "agencyName": entry.get("agencyName") or det.get("agencyName") or "",
            "agencyCode": entry.get("agencyCode") or "",
            "space1Image": st.get("space1Image") or "",
            "space2Image": st.get("space2Image") or "",
            "triggeredBy": approved_by,
        })
        _notify_peer_modules([
            "json_db/board_workflow.json",
            "records/app_state.json",
            "json_db/app_state.json",
            "records/board_signals.json",
            "json_db/board_signals.json",
            f"records/stakeholders/{safe_role}.json",
        ])
        return {
            "success": True,
            "campaignId": cid,
            "role": safe_role,
            "jobId": job_id,
            "approvedAt": now_iso,
            "boardWorkflowEntry": entry,
        }


@app.route("/api/interconnect/diy-trigger", methods=["POST"])
def api_interconnect_diy_trigger():
    """Persist DIY proof/stage updates into shared DB and push real-time trigger to TAARAA TRIGGER (5001)."""
    try:
        body = request.get_json(silent=True) or {}
        safe_role = normalize_role(body.get("role") or "")
        cid = str(body.get("campaignId") or "").strip()
        action = str(body.get("action") or "updated").strip().lower()
        if not safe_role or not cid:
            return jsonify({"success": False, "error": "Valid role and campaignId are required"}), 400

        now_iso = datetime.now(timezone.utc).isoformat()
        job_id = str(body.get("jobId") or f"exchange-{cid}").strip()
        job_code = str(body.get("jobCode") or f"JOB-{cid}").strip()
        triggered_by = str(body.get("triggeredBy") or body.get("businessName") or safe_role.title()).strip()
        s1 = (body.get("space1Image") or "").strip() or None
        s2 = (body.get("space2Image") or "").strip() or None

        with _LOCK:
            ws = load_workspace(force_refresh=True)
            app_state = load_app_state(force_refresh=True)
            bw_map = dict(app_state.get("boardWorkflow") or {})
            camps = list(ws.get("campaigns") or [])
            matched = next((c for c in camps if isinstance(c, dict) and str(c.get("id")) == cid), None)
            if matched:
                bw_map = ensure_workflow_entries_for_campaigns(bw_map, [matched], ws.get("agency"))
            entry: dict[str, Any] = dict(_as_dict(bw_map.get(cid), {
                "campaignId": cid,
                "jobCode": job_code,
                "campaignName": body.get("campaignName") or (matched.get("name") if matched else cid),
                "brandName": body.get("brandName") or (matched.get("brand") if matched else ""),
                "steps": _build_empty_board_steps(),
            }))
            steps = dict(_as_dict(entry.get("steps"), _build_empty_board_steps()))
            st = dict(_as_dict(steps.get(safe_role)))
            cur_status = str(st.get("status") or "pending").lower()
            if action == "completed":
                st["status"] = "completed"
                st["diyActive"] = False
                st["completedAt"] = body.get("completedAt") or datetime.now(timezone.utc).strftime("%d %b %Y • %H:%M UTC")
                st["completedBy"] = triggered_by
            elif cur_status != "completed":
                st["status"] = "dispatched" if (s1 and s2) else "in_progress"
                st["diyActive"] = True
            if s1:
                st["space1Image"] = s1
            if s2:
                st["space2Image"] = s2
            st["updatedBy"] = triggered_by
            st["updatedAt"] = now_iso
            steps[safe_role] = st
            entry["steps"] = steps
            entry["activeRole"] = safe_role
            entry["updatedAt"] = now_iso
            bw_map[cid] = entry
            app_state["boardWorkflow"] = bw_map

            sdoc = load_stakeholder(safe_role, force_refresh=True)
            s_jobs = dict(_as_dict(sdoc.get("jobs")))
            acc_map = dict(_as_dict(s_jobs.get("acceptedAgencyJobIds")))
            acc_map[job_id] = True
            s_jobs["acceptedAgencyJobIds"] = acc_map
            on_proc = dict(_as_dict(s_jobs.get("onProcessAgencyJobIds")))
            if action == "completed":
                on_proc.pop(job_id, None)
                comp_map = dict(_as_dict(s_jobs.get("completedAgencyJobIds")))
                comp_map[job_id] = True
                s_jobs["completedAgencyJobIds"] = comp_map
            else:
                on_proc[job_id] = True
            s_jobs["onProcessAgencyJobIds"] = on_proc
            if s1:
                p1 = dict(_as_dict(s_jobs.get("jobCompletionProofs")))
                p1[job_id] = s1
                s_jobs["jobCompletionProofs"] = p1
            if s2:
                p2 = dict(_as_dict(s_jobs.get("jobInstallerProofs")))
                p2[job_id] = s2
                s_jobs["jobInstallerProofs"] = p2
            sdoc["role"] = safe_role
            sdoc["jobs"] = s_jobs
            sdoc["updatedAt"] = now_iso

            cur_sigs = load_board_signals(force_refresh=True)
            by_role_sig = dict(cur_sigs.get("byRole") or {})
            prev_sig = dict(_as_dict(by_role_sig.get(safe_role)))
            sig_payload = {
                **prev_sig,
                "boardId": prev_sig.get("boardId") or BOARD_ID,
                "role": safe_role,
                "campaignId": cid,
                "campaignName": entry.get("campaignName") or cid,
                "brandName": entry.get("brandName") or "",
                "jobCode": job_code,
                "space1Image": s1 or st.get("space1Image"),
                "space2Image": s2 or st.get("space2Image"),
                "status": st["status"],
                "triggeredBy": triggered_by,
                "updatedAt": now_iso,
            }
            by_role_sig[safe_role] = sig_payload
            all_sig = dict(cur_sigs.get("all") or {})
            all_sig["boardId"] = all_sig.get("boardId") or BOARD_ID
            all_sig["lastUpdated"] = now_iso
            all_sig["byRole"] = by_role_sig
            save_board_signals(safe_role, sig_payload, all_sig)

            _parallel_write_json([
                ("json_db/board_workflow.json", bw_map),
                ("records/app_state.json", app_state),
                ("json_db/app_state.json", app_state),
                (f"records/stakeholders/{safe_role}.json", sdoc),
                (f"json_db/stakeholders/{safe_role}/jobs.json", s_jobs),
            ])

            ver = _bump_sync_version(f"diy_trigger:{action}:{safe_role}:{cid}")
            _trigger_board_hub({
                "action": action,
                "role": safe_role,
                "campaignId": cid,
                "jobCode": job_code,
                "campaignName": entry.get("campaignName") or cid,
                "brandName": entry.get("brandName") or "",
                "agencyName": entry.get("agencyName") or body.get("agencyName") or "",
                "agencyCode": entry.get("agencyCode") or body.get("agencyCode") or "",
                "space1Image": s1 or st.get("space1Image") or "",
                "space2Image": s2 or st.get("space2Image") or "",
                "triggeredBy": triggered_by,
            })
            _notify_peer_modules([
                "json_db/board_workflow.json",
                "records/app_state.json",
                "json_db/app_state.json",
                "records/board_signals.json",
                "json_db/board_signals.json",
                f"records/stakeholders/{safe_role}.json",
            ])
            return jsonify({
                "success": True,
                "syncVersion": ver,
                "action": action,
                "role": safe_role,
                "campaignId": cid,
                "status": st["status"],
                "boardWorkflowEntry": entry,
            })
    except Exception as err:
        return jsonify({"success": False, "error": str(err)}), 500


@app.route("/api/interconnect/approve-job", methods=["POST"])
def api_interconnect_approve_job():
    try:
        body = request.get_json(silent=True) or {}
        res = approve_stakeholder_job_in_supabase(
            campaign_id=body.get("campaignId") or "",
            role=body.get("role") or "",
            details=body,
        )
        return jsonify(res)
    except ValueError as verr:
        return jsonify({"success": False, "error": str(verr)}), 400
    except Exception as err:
        return jsonify({"success": False, "error": str(err)}), 500


# =========================================================
# OpenAI, Image Proxy & Supabase Storage Endpoints
# =========================================================

@app.route("/api/config/public", methods=["GET"])
def api_config_public():
    return jsonify({
        "supabaseUrl": SUPABASE_URL,
        "supabasePublishableKey": SUPABASE_PUBLISHABLE_KEY,
        "supabaseJwksUrl": SUPABASE_JWKS_URL,
        "supabaseBucket": SUPABASE_BUCKET,
        "supabasePublicUrl": SUPABASE_PUBLIC_BASE,
        "database": f"Supabase ({SUPABASE_BUCKET})",
        "boardSiteUrl": BOARD_SITE_URL,
        "openaiConfigured": bool(OPENAI_API_KEY),
    })


IMAGE_MODELS = ["gpt-image-1", "gpt-image-1.5", "gpt-image-1-mini"]


def _load_reference_image_bytes(ref_str: str) -> tuple[str, bytes, str] | None:
    """Resolve a brand reference image (data URL, /assets/*, or http(s) URL) to (filename, bytes, mime)."""
    if not ref_str or not isinstance(ref_str, str):
        return None
    ref = ref_str.strip()
    if not ref or ref.startswith("data:image/svg+xml") or ref.lower().endswith(".svg"):
        return None

    if ref.startswith("data:image/"):
        match = re.match(r"^data:(image/(?:png|jpeg|jpg|webp));base64,(.+)$", ref, re.IGNORECASE | re.DOTALL)
        if not match:
            return None
        mime = match.group(1).lower()
        if mime == "image/jpg":
            mime = "image/jpeg"
        ext = "jpg" if mime == "image/jpeg" else mime.split("/")[1]
        try:
            raw = base64.b64decode(match.group(2))
            return (f"reference.{ext}", raw, mime)
        except Exception:
            return None

    if ref.startswith("/assets/") or ref.startswith("/media/"):
        is_media = ref.startswith("/media/")
        rel = ref[len("/media/" if is_media else "/assets/"):].lstrip("/\\")
        base_root = os.path.realpath(MEDIA_DIR if is_media else ASSETS_DIR)
        full_path = os.path.realpath(os.path.join(base_root, rel))
        if not full_path.startswith(base_root + os.sep) or not os.path.isfile(full_path):
            return None
        ext = os.path.splitext(full_path)[1].lower()
        mime_map = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
        mime = mime_map.get(ext)
        if not mime:
            return None
        try:
            with open(full_path, "rb") as f:
                return (os.path.basename(full_path), f.read(), mime)
        except Exception:
            return None

    parsed = urlparse(ref)
    if parsed.scheme in ("http", "https"):
        try:
            resp = requests.get(ref, timeout=10)
            if not resp.ok:
                return None
            ct = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if not ct.startswith("image/") or "svg" in ct:
                return None
            if ct == "image/jpg":
                ct = "image/jpeg"
            ext = "jpg" if ct == "image/jpeg" else ct.split("/")[1]
            return (f"reference.{ext}", resp.content, ct)
        except Exception:
            return None

    return None


def _parse_openai_error(resp):
    try:
        err = (resp.json() or {}).get("error") or {}
        code = err.get("code") or err.get("type") or f"http_{resp.status_code}"
        msg = err.get("message") or f"OpenAI HTTP {resp.status_code}"
        return code, msg
    except Exception:
        return f"http_{resp.status_code}", f"OpenAI HTTP {resp.status_code}"


@app.route("/api/openai/status", methods=["GET"])
def api_openai_status():
    key = OPENAI_API_KEY or ""
    masked = f"{key[:10]}...{key[-6:]}" if len(key) > 16 else ("configured" if key else "")
    payload: dict[str, Any] = {
        "configured": bool(key),
        "maskedKey": masked,
        "models": IMAGE_MODELS,
    }
    if request.args.get("probe") == "1" and key:
        try:
            resp = requests.get(
                "https://api.openai.com/v1/models",
                headers={"Authorization": f"Bearer {key}"},
                timeout=12,
            )
            payload["probeStatus"] = resp.status_code
            payload["modelsAvailable"] = resp.ok
            if resp.ok:
                available = {m.get("id") for m in resp.json().get("data", []) if m.get("id")}
                payload["enabledImageModels"] = [m for m in IMAGE_MODELS if m in available]
            else:
                code, msg = _parse_openai_error(resp)
                payload["errorCode"] = code
                payload["error"] = msg
        except Exception as err:
            payload["modelsAvailable"] = False
            payload["error"] = str(err)
    return jsonify(payload)


@app.route("/api/openai/generate-image", methods=["POST"])
def api_openai_generate_image():
    body = request.get_json(silent=True) or {}
    role = body.get("role", "printer")
    slot = _safe_int(body.get("slot"), 1, min_val=1, max_val=4)
    day_num = _safe_int(body.get("day"), 1, min_val=1)
    campaign_id = (body.get("campaignId") or "").strip()
    campaign_name = (body.get("campaignName") or "").strip()
    brand_name = body.get("brandName", "RAMRAJ COTTON")
    location = (body.get("location") or "").strip()
    prompt = (body.get("prompt") or "").strip() or build_role_prompt(role, slot, brand_name, location=location)
    reference_image = body.get("referenceImage") or ""
    quality = (body.get("quality") or "high").strip().lower()
    if quality not in ("low", "medium", "high", "auto"):
        quality = "high"
    size = body.get("size", "1536x1024")

    if not OPENAI_API_KEY:
        return jsonify({
            "success": False,
            "error": "OPENAI_API_KEY not configured",
            "errorCode": "missing_api_key",
            "provider": "openai",
            "prompt": prompt,
        })

    ref_img = _load_reference_image_bytes(reference_image)
    if ref_img is None and (campaign_id or brand_name or campaign_name):
        resolved_ref_url = resolve_campaign_creative_url(
            campaign_id=campaign_id,
            brand_name=brand_name,
            campaign_name=campaign_name,
        )
        if resolved_ref_url:
            reference_image = resolved_ref_url
            ref_img = _load_reference_image_bytes(resolved_ref_url)

    def _openai_output_key() -> str:
        ts_ms = int(time.time() * 1000)
        if role == "daily-audit" and campaign_id:
            safe_cid = re.sub(r"[^a-zA-Z0-9._-]", "_", campaign_id) or "campaign"
            return f"campaigns/{safe_cid}/daily_audit/day{day_num:02d}_slot{slot}_{ts_ms}.png"
        return f"openai/{role}_slot{slot}_{ts_ms}.png"

    last_error_code: str | None = None
    last_error_msg: str | None = None
    last_status = 500

    # Tier 1: Reference Image-to-Image Edit so the generated photo matches the brand's exact poster/product
    if ref_img is not None:
        filename, raw_bytes, mime_type = ref_img
        edit_prompt = (
            f"{prompt} "
            f"STRICT PHOTOREALISM & REFERENCE ADHERENCE: Embed the exact campaign poster/creative from the provided reference image "
            f"(Brand: {brand_name}{f', Campaign: {campaign_name}' if campaign_name else ''}) verbatim onto the physical printed flex/billboard/signage surface — "
            f"preserve every logo, exact text wording, fonts, faces/products, colors, and graphic layout 100% faithfully with natural lighting, shadows, and true physical perspective. "
            f"Produce a real-world candid 35mm DSLR photograph with authentic surface textures — zero CGI look, zero UI bars or text overlays."
        )
        for model in IMAGE_MODELS:
            try:
                form_data = {
                    "model": model,
                    "prompt": edit_prompt[:3900],
                    "size": size,
                    "quality": quality,
                }
                if model == "gpt-image-1":
                    form_data["input_fidelity"] = "high"
                resp = requests.post(
                    "https://api.openai.com/v1/images/edits",
                    headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
                    data=form_data,
                    files={"image[]": (filename, raw_bytes, mime_type)},
                    timeout=140,
                )
                if not resp.ok and resp.status_code == 400 and "input_fidelity" in form_data and "input_fidelity" in (resp.text or "").lower():
                    form_data.pop("input_fidelity", None)
                    resp = requests.post(
                        "https://api.openai.com/v1/images/edits",
                        headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
                        data=form_data,
                        files={"image[]": (filename, raw_bytes, mime_type)},
                        timeout=140,
                    )
                if resp.ok:
                    data = resp.json()
                    item = (data.get("data") or [{}])[0]
                    if item.get("b64_json"):
                        supabase_url: str | None = None
                        uploaded_key = ""
                        try:
                            raw_png = base64.b64decode(item["b64_json"])
                            ok_sb, uploaded_url, obj_key, _err = upload_image_bytes(
                                raw_png,
                                _openai_output_key(),
                                "image/png",
                            )
                            if ok_sb and uploaded_url:
                                supabase_url = uploaded_url
                                uploaded_key = obj_key or ""
                        except Exception:
                            pass
                        return jsonify({
                            "success": True,
                            "imageUrl": f"data:image/png;base64,{item['b64_json']}",
                            "supabaseUrl": supabase_url,
                            "objectKey": uploaded_key,
                            "resolvedReferenceUrl": reference_image if isinstance(reference_image, str) and not reference_image.startswith("data:") else "",
                            "prompt": prompt,
                            "provider": f"openai-{model}-edit",
                            "model": model,
                            "usedReferenceImage": True,
                        })
                    if item.get("url"):
                        return jsonify({
                            "success": True,
                            "imageUrl": item["url"],
                            "prompt": prompt,
                            "provider": f"openai-{model}-edit",
                            "model": model,
                            "usedReferenceImage": True,
                        })
                last_status = resp.status_code
                last_error_code, last_error_msg = _parse_openai_error(resp)
                if resp.status_code in (401, 429) or last_error_code in (
                    "credit_balance_exhausted",
                    "insufficient_quota",
                    "invalid_api_key",
                ):
                    return jsonify({
                        "success": False,
                        "error": last_error_msg,
                        "errorCode": last_error_code,
                        "httpStatus": last_status,
                        "provider": "openai",
                        "prompt": prompt,
                    })
            except Exception as err:
                last_error_code = "request_exception"
                last_error_msg = str(err)

    # Tier 2: Text-to-Image Generation using gpt-image-2 / gpt-image-2.6-sunburst / gpt-image-1.5
    for model in IMAGE_MODELS:
        try:
            resp = requests.post(
                "https://api.openai.com/v1/images/generations",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {OPENAI_API_KEY}",
                },
                json={
                    "model": model,
                    "prompt": prompt[:3900],
                    "n": 1,
                    "size": size,
                    "quality": quality,
                },
                timeout=140,
            )
            if resp.ok:
                data = resp.json()
                item = (data.get("data") or [{}])[0]
                if item.get("b64_json"):
                    supabase_url: str | None = None
                    uploaded_key = ""
                    try:
                        raw_png = base64.b64decode(item["b64_json"])
                        ok_sb, uploaded_url, obj_key, _err = upload_image_bytes(
                            raw_png,
                            _openai_output_key(),
                            "image/png",
                        )
                        if ok_sb and uploaded_url:
                            supabase_url = uploaded_url
                            uploaded_key = obj_key or ""
                    except Exception:
                        pass
                    return jsonify({
                        "success": True,
                        "imageUrl": f"data:image/png;base64,{item['b64_json']}",
                        "supabaseUrl": supabase_url,
                        "objectKey": uploaded_key,
                        "prompt": prompt,
                        "provider": f"openai-{model}",
                        "model": model,
                        "usedReferenceImage": False,
                    })
                if item.get("url"):
                    return jsonify({
                        "success": True,
                        "imageUrl": item["url"],
                        "prompt": prompt,
                        "provider": f"openai-{model}",
                        "model": model,
                        "usedReferenceImage": False,
                    })
            last_status = resp.status_code
            last_error_code, last_error_msg = _parse_openai_error(resp)
            if resp.status_code in (401, 429) or last_error_code in (
                "credit_balance_exhausted",
                "insufficient_quota",
                "invalid_api_key",
            ):
                return jsonify({
                    "success": False,
                    "error": last_error_msg,
                    "errorCode": last_error_code,
                    "httpStatus": last_status,
                    "provider": "openai",
                    "prompt": prompt,
                })
        except Exception as err:
            last_error_code = "request_exception"
            last_error_msg = str(err)

    return jsonify({
        "success": False,
        "error": last_error_msg or "OpenAI image generation failed",
        "errorCode": last_error_code or "generation_failed",
        "httpStatus": last_status,
        "provider": "openai",
        "prompt": prompt,
    })


@app.route("/api/openai/vision", methods=["POST"])
def api_openai_vision():
    body = request.get_json(silent=True) or {}
    image_url = (body.get("imageUrl") or "").strip()
    if not image_url:
        return jsonify({"success": False, "description": ""})

    if image_url.startswith("data:image/svg+xml") or image_url.endswith(".svg"):
        desc = (
            "RAMRAJ COTTON festive commercial advertisement: prominent golden 'RAMRAJ COTTON' brand typography "
            "logo at the top, traditional South Indian festive menswear featuring pristine white silk dhoti with "
            "an ornate golden zari border (veshti) paired with a matching crisp silk kurta shirt, festive auspicious "
            "maroon and gold background accents, elegant commercial advertising photography."
        )
        return jsonify({"success": True, "description": desc})

    try:
        resp = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {OPENAI_API_KEY}",
            },
            json={
                "model": "gpt-4o-mini",
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": (
                                    "You are an expert art director analyzing this brand advertisement artwork for commercial "
                                    "OOH billboard and print production. Describe brand identity, products featured, color palette, "
                                    "and visual composition in 2-3 vivid sentences so an AI generator can preserve the exact design."
                                ),
                            },
                            {"type": "image_url", "image_url": {"url": image_url}},
                        ],
                    }
                ],
                "max_tokens": 280,
            },
            timeout=12,
        )
        if resp.ok:
            data = resp.json()
            desc = (
                ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            ).strip()
            if desc:
                return jsonify({"success": True, "description": desc})
        return jsonify({"success": False, "description": ""})
    except Exception:
        return jsonify({"success": False, "description": ""})


@app.route("/api/proxy-image", methods=["GET"])
def api_proxy_image():
    target = (request.args.get("url") or "").strip()
    if not target:
        return jsonify({"error": "Missing url parameter"}), 400
    parsed = urlparse(target)
    if parsed.scheme != "https" or parsed.hostname != "image.pollinations.ai":
        return jsonify({"error": "Disallowed proxy host"}), 403
    try:
        resp = requests.get(target, timeout=8)
        if not resp.ok:
            return jsonify({"error": f"Upstream HTTP {resp.status_code}"}), 502
        content_type = resp.headers.get("Content-Type", "image/jpeg")
        return Response(
            resp.content,
            status=200,
            content_type=content_type,
            headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "no-store"},
        )
    except Exception as err:
        return jsonify({"error": str(err)}), 504


def _decode_media_input(file_data: str) -> tuple[bytes | None, str | None, str | None]:
    """Convert base64 data URI, utf8 SVG URI, or HTTP image URL into (bytes, content_type, ext)."""
    if not file_data or not isinstance(file_data, str):
        return None, None, None
    s = file_data.strip()
    ext_map = {
        "image/jpeg": "jpg",
        "image/jpg": "jpg",
        "image/png": "png",
        "image/webp": "webp",
        "image/gif": "gif",
        "image/svg+xml": "svg",
        "application/pdf": "pdf",
    }

    if s.startswith("data:"):
        b64_match = re.match(r"^data:([^;,]+);base64,(.+)$", s, re.IGNORECASE | re.DOTALL)
        if b64_match:
            mime = b64_match.group(1).lower()
            raw = base64.b64decode(b64_match.group(2))
            return raw, mime, ext_map.get(mime, "bin")
        utf8_match = re.match(r"^data:image/svg\+xml(?:;charset=[^,;]+)?;utf8,(.+)$", s, re.IGNORECASE | re.DOTALL)
        if utf8_match:
            from urllib.parse import unquote
            svg_text = unquote(utf8_match.group(1))
            return svg_text.encode("utf-8"), "image/svg+xml", "svg"
        return None, None, None

    parsed = urlparse(s)
    if parsed.scheme in ("http", "https"):
        resp = requests.get(s, timeout=15)
        if resp.ok:
            ct = (resp.headers.get("Content-Type") or "application/octet-stream").split(";")[0].strip().lower()
            return resp.content, ct, ext_map.get(ct, "jpg")

    return None, None, None


def _save_local_media(raw_bytes: bytes, object_key: str) -> str:
    clean_key = re.sub(r"[^a-zA-Z0-9/._-]", "_", object_key.lstrip("/"))
    media_root = os.path.realpath(MEDIA_DIR)
    os.makedirs(media_root, exist_ok=True)
    target = os.path.realpath(os.path.join(media_root, clean_key))
    if not target.startswith(media_root + os.sep):
        raise ValueError("Invalid media path")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "wb") as f:
        f.write(raw_bytes)
    return f"/media/{clean_key}"


@app.route("/media/<path:filename>")
def serve_media(filename):
    clean_key = (filename or "").replace("\\", "/").lstrip("/")
    if not clean_key:
        return ("", 404)
    media_root = os.path.realpath(MEDIA_DIR)
    try:
        os.makedirs(media_root, exist_ok=True)
    except OSError:
        pass
    target = os.path.realpath(os.path.join(media_root, clean_key))
    if not target.startswith(media_root + os.sep):
        return ("", 404)
    if os.path.isfile(target):
        return send_from_directory(MEDIA_DIR, clean_key)

    encoded_key = quote(clean_key, safe="/")
    upstreams = [
        f"{SUPABASE_PUBLIC_BASE}/{encoded_key}",
        f"{SUPABASE_PUBLIC_BASE}/images/{encoded_key}",
    ]
    try:
        b_parsed = urlparse(BOARD_SITE_URL)
        r_parsed = urlparse(f"http://{request.host or ''}")
        loopback = {"127.0.0.1", "localhost", "::1"}
        board_is_loopback = (b_parsed.hostname or "").lower() in loopback
        same_host = b_parsed.netloc.lower() == r_parsed.netloc.lower() or (
            board_is_loopback
            and (r_parsed.hostname or "").lower() in loopback
            and (b_parsed.port or 80) == (r_parsed.port or 80)
        )
        if BOARD_SITE_URL and not same_host and not (_IS_SERVERLESS and board_is_loopback):
            upstreams.append(f"{BOARD_SITE_URL.rstrip('/')}/media/{encoded_key}")
    except Exception:
        pass

    for upstream in upstreams:
        try:
            resp = requests.get(upstream, timeout=5)
            if resp.ok and resp.content:
                try:
                    _save_local_media(resp.content, clean_key)
                except Exception:
                    pass
                return Response(
                    resp.content,
                    status=200,
                    content_type=resp.headers.get("Content-Type", "image/jpeg"),
                    headers={"Cache-Control": "public, max-age=3600"},
                )
        except Exception:
            continue
    return ("", 404)


@app.route("/api/supabase/status", methods=["GET"])
@app.route("/api/storage/status", methods=["GET"])
def api_supabase_status():
    connected, _info, latency_ms, err = check_bucket_health()
    auth_state = get_supabase_auth_state()
    return jsonify({
        "success": connected,
        "connected": connected,
        "provider": "supabase",
        "host": SUPABASE_URL.replace("https://", "").replace("http://", ""),
        "bucket": SUPABASE_BUCKET,
        "publicUrl": SUPABASE_PUBLIC_BASE,
        "authMode": auth_state.get("mode", "unknown"),
        "canWrite": bool(auth_state.get("canWrite")),
        "secretKeyValid": bool(auth_state.get("secretKeyValid")),
        "warning": auth_state.get("warning"),
        "latencyMs": latency_ms,
        "error": err,
    })


@app.route("/api/supabase/images", methods=["GET"])
@app.route("/api/storage/images", methods=["GET"])
def api_supabase_images():
    role = normalize_role(request.args.get("role", "")) or (request.args.get("role", "").strip().lower())
    campaign_id = (request.args.get("campaignId", "") or "").strip()
    slot1_file = (request.args.get("slot1File", "") or "").strip()
    slot2_file = (request.args.get("slot2File", "") or "").strip()
    refresh = (request.args.get("refresh", "") or "").strip().lower() in ("1", "true", "yes")

    data = list_image_objects(force_refresh=refresh)
    by_fn = data.get("byFilename") or {}
    by_cr = data.get("byCampaignRole") or {}
    by_role = data.get("byRole") or {}

    def _resolve(slot_num: str, fn_hint: str) -> str:
        if fn_hint and by_fn.get(fn_hint):
            return by_fn[fn_hint]
        if campaign_id and role:
            cr_url = (by_cr.get(campaign_id) or {}).get(role, {}).get(slot_num)
            if cr_url:
                return cr_url
        if role:
            r_url = (by_role.get(role) or {}).get(slot_num)
            if r_url:
                return r_url
        return ""

    return jsonify({
        **data,
        "resolved": {
            "space1Image": _resolve("1", slot1_file),
            "space2Image": _resolve("2", slot2_file),
            "creativeUrl": (data.get("byCampaignCreative") or {}).get(campaign_id, "") if campaign_id else "",
            "dailyAudit": (data.get("byCampaignDailyAudit") or {}).get(campaign_id, {}) if campaign_id else {},
        },
    })


@app.route("/api/supabase/upload", methods=["POST"])
@app.route("/api/storage/upload", methods=["POST"])
def api_supabase_upload():
    body = request.get_json(silent=True) or {}
    file_data = body.get("fileDataOrUrl") or ""
    folder = re.sub(r"[^a-zA-Z0-9/_-]", "_", (body.get("folder") or "taaraa_os/uploads").strip()).strip("/")
    raw_name = (body.get("fileName") or body.get("publicId") or "media").strip()
    safe_base = re.sub(r"[^a-zA-Z0-9._-]", "_", os.path.splitext(raw_name)[0])[:64] or "media"

    if not file_data:
        return jsonify({"success": False, "isSupabase": False, "error": "Missing fileDataOrUrl"}), 400

    if isinstance(file_data, str) and is_supabase_url(file_data):
        obj_key = ""
        marker = f"/{SUPABASE_BUCKET}/"
        if marker in file_data:
            obj_key = file_data.split(marker, 1)[1]
        return jsonify({
            "success": True,
            "url": file_data,
            "objectKey": obj_key,
            "provider": "supabase",
            "isSupabase": True,
        })

    try:
        raw_bytes, mime_type, ext = _decode_media_input(file_data)
        if not raw_bytes:
            return jsonify({"success": False, "url": file_data, "isSupabase": False, "error": "Unsupported media format"}), 400
        ext = ext or "bin"
        mime_type = mime_type or "image/jpeg"

        unique_pid = f"{safe_base}_{int(time.time() * 1000)}"
        object_key = f"{folder}/{unique_pid}.{ext}"
        ok, public_url, final_key, err_msg = upload_image_bytes(raw_bytes, object_key, mime_type)
        if ok and public_url:
            return jsonify({
                "success": True,
                "url": public_url,
                "objectKey": final_key,
                "provider": "supabase",
                "isSupabase": True,
            })
        local_url = _save_local_media(raw_bytes, object_key)
        return jsonify({
            "success": True,
            "url": local_url,
            "objectKey": object_key,
            "provider": "local",
            "isSupabase": False,
            "fallbackLocal": True,
            "supabaseError": err_msg,
        })
    except Exception as err:
        return jsonify({
            "success": False,
            "url": file_data,
            "isSupabase": False,
            "error": str(err),
        }), 500


@app.route("/api/db/campaign-creative", methods=["POST"])
def api_db_campaign_creative():
    body = request.get_json(silent=True) or {}
    campaign_id = (body.get("campaignId") or "").strip()
    file_data = body.get("fileDataOrUrl") or body.get("imageUrl") or ""
    raw_name = (body.get("fileName") or "creative").strip()
    brand_name = (body.get("brandName") or "").strip()
    campaign_name = (body.get("campaignName") or "").strip()
    job_code = (body.get("jobCode") or "").strip()
    file_size = (body.get("fileSize") or "").strip()

    if not campaign_id:
        return jsonify({"success": False, "error": "campaignId is required"}), 400
    if not file_data:
        return jsonify({"success": False, "error": "fileDataOrUrl is required"}), 400

    safe_cid = re.sub(r"[^a-zA-Z0-9._-]", "_", campaign_id) or "campaign"
    safe_base = re.sub(r"[^a-zA-Z0-9._-]", "_", os.path.splitext(raw_name)[0])[:64] or "creative"

    final_url = ""
    obj_key = ""
    provider = "supabase"
    is_sb = False
    fallback_local = False
    sb_error: str | None = None

    try:
        if isinstance(file_data, str) and is_supabase_url(file_data):
            final_url = file_data
            marker = f"/{SUPABASE_BUCKET}/"
            if marker in file_data:
                obj_key = file_data.split(marker, 1)[1]
            is_sb = True
        else:
            raw_bytes, mime_type, ext = _decode_media_input(file_data)
            if not raw_bytes:
                return jsonify({"success": False, "isSupabase": False, "error": "Unsupported media format"}), 400
            ext = ext or "bin"
            mime_type = mime_type or "image/jpeg"

            unique_pid = f"{safe_base}_{int(time.time() * 1000)}"
            object_key = f"taaraa_os/campaigns/{safe_cid}/creative/{unique_pid}.{ext}"
            ok, public_url, final_key, err_msg = upload_image_bytes(raw_bytes, object_key, mime_type)
            if ok and public_url:
                final_url = public_url
                obj_key = final_key
                is_sb = True
            else:
                final_url = _save_local_media(raw_bytes, object_key)
                obj_key = object_key
                provider = "local"
                is_sb = False
                fallback_local = True
                sb_error = err_msg

        saved = save_campaign_creative_record(
            campaign_id=campaign_id,
            image_url=final_url,
            file_name=raw_name,
            object_key=obj_key,
            brand_name=brand_name,
            campaign_name=campaign_name,
            job_code=job_code,
            is_supabase=is_sb,
            file_size=file_size,
        )
        return jsonify({
            "success": True,
            "url": final_url,
            "supabaseUrl": final_url if is_sb else None,
            "objectKey": obj_key,
            "provider": provider,
            "isSupabase": is_sb,
            "campaignId": saved["campaignId"],
            "jobCode": saved["jobCode"],
            "fileName": saved["fileName"],
            "uploadedAt": saved["uploadedAt"],
            "boardWorkflowEntry": saved["boardWorkflowEntry"],
            "brandCreativeEntry": saved["brandCreativeEntry"],
            "fallbackLocal": fallback_local,
            **({"supabaseError": sb_error} if sb_error else {}),
        })
    except Exception as err:
        return jsonify({
            "success": False,
            "isSupabase": is_sb,
            "url": final_url or None,
            "error": str(err),
        }), 500


@app.route("/api/db/ibox", methods=["GET"])
def api_db_ibox():
    try:
        campaign_id = (request.args.get("campaignId", "") or "").strip()
        refresh = (request.args.get("refresh", "") or "").strip().lower() in ("1", "true", "yes")
        feeds = load_ibox_feeds(force_refresh=refresh)
        return jsonify({
            "success": True,
            "iboxFeeds": feeds,
            "ibox": feeds.get(campaign_id) if campaign_id else None,
        })
    except Exception as err:
        return jsonify({"success": False, "iboxFeeds": {}, "error": str(err)}), 500


@app.route("/api/db/ibox/sync-completed", methods=["POST"])
def api_db_ibox_sync_completed():
    try:
        body = request.get_json(silent=True) or {}
        cid = (body.get("campaignId") or "").strip()
        if cid:
            res = sync_completed_campaign_to_ibox(cid, day=_safe_int(body.get("day"), 1, min_val=1))
            return jsonify({"success": True, "campaignId": cid, "ibox": res})
        summary = backfill_all_completed_ibox_feeds()
        return jsonify({"success": True, **summary})
    except Exception as err:
        return jsonify({"success": False, "error": str(err)}), 500


@app.route("/api/db/daily-proof", methods=["POST"])
def api_db_daily_proof():
    body = request.get_json(silent=True) or {}
    campaign_id = (body.get("campaignId") or "").strip() or "CMP-004"
    try:
        day_num = max(1, int(body.get("day") or 1))
    except Exception:
        day_num = 1
    slot_num, slot_key = _normalize_daily_slot(slot=body.get("slot"), slot_key=body.get("slotKey"))
    img_input = body.get("imageUrl") or body.get("fileDataOrUrl") or ""
    job_code = (body.get("jobCode") or "").strip()
    brand_name = (body.get("brandName") or "").strip()
    campaign_name = (body.get("campaignName") or "").strip()
    asset_code = (body.get("assetCode") or "").strip()
    location = (body.get("location") or "").strip()

    if not img_input:
        return jsonify({"success": False, "error": "imageUrl or fileDataOrUrl is required"}), 400

    safe_cid = re.sub(r"[^a-zA-Z0-9._-]", "_", campaign_id) or "campaign"
    final_url = ""
    obj_key = ""
    provider = "supabase"
    is_sb = False
    fallback_local = False
    sb_error: str | None = None

    try:
        if isinstance(img_input, str) and is_supabase_url(img_input):
            final_url = img_input
            marker = f"/{SUPABASE_BUCKET}/"
            if marker in img_input:
                obj_key = img_input.split(marker, 1)[1]
            is_sb = True
        else:
            raw_bytes, mime_type, ext = _decode_media_input(img_input)
            if not raw_bytes:
                return jsonify({"success": False, "isSupabase": False, "error": "Unsupported media format"}), 400
            ext = ext or "bin"
            mime_type = mime_type or "image/jpeg"
            object_key = f"taaraa_os/campaigns/{safe_cid}/daily_audit/day{day_num:02d}_slot{slot_num}_{int(time.time() * 1000)}.{ext}"
            ok, public_url, final_key, err_msg = upload_image_bytes(raw_bytes, object_key, mime_type)
            if ok and public_url:
                final_url = public_url
                obj_key = final_key
                is_sb = True
            else:
                final_url = _save_local_media(raw_bytes, object_key)
                obj_key = object_key
                provider = "local"
                is_sb = False
                fallback_local = True
                sb_error = err_msg

        saved = save_campaign_daily_proof(
            campaign_id=campaign_id,
            day=day_num,
            slot_key=slot_key,
            image_url=final_url,
            slot=slot_num,
            object_key=obj_key,
            job_code=job_code,
            brand_name=brand_name,
            campaign_name=campaign_name,
            asset_code=asset_code,
            location=location,
            is_supabase=is_sb,
        )
        return jsonify({
            "success": True,
            "url": final_url,
            "supabaseUrl": final_url if is_sb else None,
            "objectKey": obj_key,
            "provider": provider,
            "isSupabase": is_sb,
            "campaignId": saved["campaignId"],
            "jobCode": saved["jobCode"],
            "day": saved["day"],
            "slot": saved["slot"],
            "slotKey": saved["slotKey"],
            "ibox": saved["ibox"],
            "boardWorkflowEntry": saved["boardWorkflowEntry"],
            "fallbackLocal": fallback_local,
            **({"supabaseError": sb_error} if sb_error else {}),
        })
    except Exception as err:
        return jsonify({
            "success": False,
            "isSupabase": is_sb,
            "url": final_url or None,
            "error": str(err),
        }), 500


_CLEAN_RESET_VERSION = "20261220_v2"
_MODULE_DATA_DIR = os.path.join(LOCAL_DATA_DIR, "meta") if _IS_SERVERLESS else os.path.join(BASE_DIR, "data")
_CLEAN_RESET_MARKER = os.path.join(_MODULE_DATA_DIR, f".clean_reset_done_{_CLEAN_RESET_VERSION}")
_CLEAN_RESET_APPLIED = _IS_SERVERLESS or os.path.isfile(_CLEAN_RESET_MARKER)


def wipe_all_data(*, include_cloud: bool = True, verbose: bool = False) -> dict:
    """Erase stakeholders local media/caches and optionally wipe shared docs, Postgres rows, and Storage objects."""
    import shutil

    summary: dict[str, Any] = {
        "success": True,
        "includeCloud": include_cloud,
        "localFilesRemoved": 0,
        "uploadsRemoved": 0,
        "dbCleared": False,
        "storageObjectsRemoved": 0,
        "errors": [],
    }
    errors: list[str] = []

    # 1. Always clear stakeholders module-local media & inline image caches
    if os.path.isdir(MEDIA_DIR):
        for _root, _dirs, files in os.walk(MEDIA_DIR):
            summary["uploadsRemoved"] += len(files)
        try:
            shutil.rmtree(MEDIA_DIR)
        except Exception as err:
            errors.append(f"uploads: {err}")
    os.makedirs(MEDIA_DIR, exist_ok=True)
    with _INLINE_IMG_LOCK:
        _INLINE_IMG_STORE.clear()
        _INLINE_IMG_OFFLOADED.clear()
    invalidate_supabase_cache(None, reason="reset_all")

    if include_cloud:
        with _LOCK:
            # 2. Clear shared local fallback JSON document store
            with _LOCAL_STORE_LOCK:
                if os.path.isdir(LOCAL_DOC_DIR):
                    for _root, _dirs, files in os.walk(LOCAL_DOC_DIR):
                        summary["localFilesRemoved"] += len(files)
                    try:
                        shutil.rmtree(LOCAL_DOC_DIR)
                    except Exception as err:
                        errors.append(f"local_documents: {err}")
                os.makedirs(LOCAL_DOC_DIR, exist_ok=True)
                _LOCAL_PENDING_SYNC.clear()
                try:
                    _save_pending_sync_manifest()
                except Exception as err:
                    errors.append(f"pending_sync: {err}")

            # 3. Clear Supabase Postgres app_documents rows
            try:
                if _use_db_table():
                    resp = _get_session().delete(
                        f"{SUPABASE_URL}/rest/v1/{quote(SUPABASE_DB_TABLE, safe='')}",
                        params={"path": "neq.__keep_none__"},
                        headers=_auth_headers({"Prefer": "return=minimal"}),
                        timeout=30,
                    )
                    if resp.ok:
                        summary["dbCleared"] = True
                    else:
                        errors.append(f"Postgres DELETE HTTP {resp.status_code}: {resp.text[:200]}")
            except Exception as err:
                errors.append(f"Postgres clear: {err}")

            # 4. Delete Supabase Storage objects under records/, json_db/, taaraa_os/, images/
            for prefix in ("records", "json_db", "taaraa_os", "images"):
                try:
                    items = _list_prefix_recursive(prefix)
                    keys = [str(it.get("key")) for it in items if isinstance(it, dict) and it.get("key")]
                    for i in range(0, len(keys), 100):
                        batch = keys[i : i + 100]
                        ok, err = delete_objects(batch)
                        if ok:
                            summary["storageObjectsRemoved"] += len(batch)
                        elif err:
                            errors.append(f"Storage delete ({prefix}): {err}")
                except Exception as err:
                    errors.append(f"Storage list ({prefix}): {err}")

            # 5. Write clean empty baseline documents with resetToken marker
            empty_ws = default_workspace()
            clean_app_state = {
                "resetToken": _CLEAN_RESET_VERSION,
                "resetAt": datetime.now(timezone.utc).isoformat(),
                "readNotifications": [],
                "boardWorkflow": {},
                "brandCreativesMap": {},
                "iboxFeeds": {},
            }
            baseline_docs: list[tuple[str, Any]] = [
                ("records/workspace.json", empty_ws),
                ("json_db/workspace.json", empty_ws),
                ("json_db/campaigns.json", []),
                ("records/app_state.json", clean_app_state),
                ("json_db/app_state.json", clean_app_state),
                ("json_db/board_workflow.json", {}),
                ("json_db/brand_creatives.json", {}),
                ("records/stakeholder_dispatches.json", {}),
                ("json_db/stakeholder_dispatches.json", {}),
                ("records/ibox_feeds.json", {}),
                ("json_db/ibox_feeds.json", {}),
                ("records/pipelines.json", {}),
                ("json_db/pipelines.json", {}),
                ("records/workflow_events.json", []),
                ("json_db/workflow_events.json", []),
                ("records/image_requests.json", []),
                ("json_db/image_requests.json", []),
            ]
            try:
                _parallel_write_json(baseline_docs)
            except Exception as err:
                errors.append(f"baseline write: {err}")

    summary["errors"] = errors
    if errors:
        summary["success"] = False
    if verbose:
        print(f"[TAARAA Stakeholders] Reset complete: {json.dumps(summary, indent=2)}")
    return summary


def _mark_clean_reset_done() -> None:
    global _CLEAN_RESET_APPLIED
    try:
        os.makedirs(_MODULE_DATA_DIR, exist_ok=True)
        with open(_CLEAN_RESET_MARKER, "w", encoding="utf-8") as fh:
            fh.write(datetime.now(timezone.utc).isoformat())
    except OSError:
        pass
    _CLEAN_RESET_APPLIED = True


def _ensure_clean_reset_once() -> None:
    global _CLEAN_RESET_APPLIED
    if _CLEAN_RESET_APPLIED:
        return
    with _LOCK:
        if _CLEAN_RESET_APPLIED or os.path.isfile(_CLEAN_RESET_MARKER):
            _CLEAN_RESET_APPLIED = True
            return
        existing_app = read_json_record("app_state.json", default={}, force_refresh=True)
        already_reset_cloud = (
            isinstance(existing_app, dict)
            and existing_app.get("resetToken") == _CLEAN_RESET_VERSION
        )
        wipe_all_data(include_cloud=not already_reset_cloud, verbose=True)
        _mark_clean_reset_done()


@app.before_request
def _auto_clean_reset_before_request():
    if not _CLEAN_RESET_APPLIED:
        _ensure_clean_reset_once()


@app.route("/api/db/reset-all", methods=["POST"])
def api_db_reset_all():
    res = wipe_all_data(include_cloud=True, verbose=False)
    _mark_clean_reset_done()
    return jsonify(res), (200 if res.get("success") else 500)




# ===========================================================================
# Integrated Proof Runner IoT Box & QR Activation Endpoints
# ===========================================================================

_IOT_BOX_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_IOT_BOX_TTL = 6.0
_IOT_IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".gif")


def _list_iot_folder_images(prefix: str, folder_label: str) -> list[dict[str, Any]]:
    clean_prefix = (prefix or "").strip("/")
    try:
        resp = _get_session().post(
            f"{SUPABASE_URL}/storage/v1/object/list/{quote(SUPABASE_BUCKET, safe='')}",
            json={
                "prefix": clean_prefix,
                "limit": 200,
                "offset": 0,
                "sortBy": {"column": "updated_at", "order": "desc"},
            },
            headers=_auth_headers({"Content-Type": "application/json"}),
            timeout=12,
        )
        if not resp.ok:
            return []
        rows = resp.json()
        if not isinstance(rows, list):
            return []
        out: list[dict[str, Any]] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            name = str(row.get("name") or "").strip("/")
            if not name or row.get("id") is None:
                continue
            if not any(name.lower().endswith(ext) for ext in _IOT_IMAGE_EXTS):
                continue
            full_path = f"{clean_prefix}/{name}" if clean_prefix else name
            ts = str(row.get("updated_at") or row.get("created_at") or "")
            out.append({
                "name": name,
                "path": full_path,
                "folder": folder_label,
                "url": f"{SUPABASE_PUBLIC_BASE}/{quote(full_path, safe='/')}",
                "updatedAt": ts,
            })
        out.sort(key=lambda x: (x.get("updatedAt") or "", x.get("name") or ""), reverse=True)
        return out
    except Exception:
        return []


def list_iot_box_images(device_id: str = "RZMT001", force_refresh: bool = False) -> dict[str, Any]:
    safe_dev = re.sub(r"[^A-Za-z0-9._-]", "", (device_id or "RZMT001").strip()) or "RZMT001"
    now = time.time()
    if not force_refresh:
        with _CACHE_LOCK:
            cached = _IOT_BOX_CACHE.get(safe_dev)
            if cached and (now - cached[0]) < _IOT_BOX_TTL:
                return cached[1]

    folders = (
        ("qr_activation", f"{safe_dev}/qr_activation"),
        ("morning", f"{safe_dev}/morning"),
        ("evening", f"{safe_dev}/evening"),
    )
    results: dict[str, list[dict[str, Any]]] = {"qr_activation": [], "morning": [], "evening": []}
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {label: ex.submit(_list_iot_folder_images, pfx, label) for label, pfx in folders}
        for label, fut in futs.items():
            try:
                results[label] = fut.result(timeout=14) or []
            except Exception:
                results[label] = []

    qr_imgs = results["qr_activation"]
    morning_imgs = results["morning"]
    evening_imgs = results["evening"]
    all_imgs = sorted(
        qr_imgs + morning_imgs + evening_imgs,
        key=lambda x: (x.get("updatedAt") or "", x.get("name") or ""),
        reverse=True,
    )
    payload: dict[str, Any] = {
        "success": True,
        "deviceId": safe_dev,
        "bucket": SUPABASE_BUCKET,
        "latestQrImage": qr_imgs[0] if qr_imgs else None,
        "latestMorningImage": morning_imgs[0] if morning_imgs else None,
        "latestEveningImage": evening_imgs[0] if evening_imgs else None,
        "latestImage": (qr_imgs[0] if qr_imgs else (all_imgs[0] if all_imgs else None)),
        "qrActivation": qr_imgs[:40],
        "morning": morning_imgs[:40],
        "evening": evening_imgs[:40],
        "counts": {
            "qrActivation": len(qr_imgs),
            "morning": len(morning_imgs),
            "evening": len(evening_imgs),
            "total": len(all_imgs),
        },
        "fetchedAt": datetime.now(timezone.utc).isoformat(),
    }
    with _CACHE_LOCK:
        _IOT_BOX_CACHE[safe_dev] = (now, payload)
    return payload


@app.route("/api/supabase/iot-box-images", methods=["GET"])
@app.route("/api/storage/iot-box-images", methods=["GET"])
def api_supabase_iot_box_images():
    device_id = (request.args.get("deviceId") or request.args.get("device_id") or "RZMT001").strip() or "RZMT001"
    refresh = (request.args.get("refresh") or "").strip().lower() in ("1", "true", "yes")
    try:
        return jsonify(list_iot_box_images(device_id=device_id, force_refresh=refresh))
    except Exception as err:
        return jsonify({"success": False, "deviceId": device_id, "error": str(err)}), 500

# ===========================================================================
# QR-based Billboard Image Capture Activation API Integration
# ===========================================================================

def _ist_now_iso() -> str:
    """Return current timestamp in IST (+05:30), e.g. 2026-12-19T12:30:00+05:30."""
    return datetime.now(_IST_TZ).replace(microsecond=0).isoformat()


def _qr_local_file(name: str) -> str:
    try:
        os.makedirs(LOCAL_DATA_DIR, exist_ok=True)
    except OSError:
        pass
    return os.path.join(LOCAL_DATA_DIR, name)


def _qr_local_read(name: str, default: Any) -> Any:
    try:
        fp = _qr_local_file(name)
        if not os.path.isfile(fp):
            return copy.deepcopy(default)
        with open(fp, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return copy.deepcopy(default)


def _qr_local_write(name: str, payload: Any) -> None:
    try:
        fp = _qr_local_file(name)
        tmp = f"{fp}.tmp.{threading.get_ident()}"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
        os.replace(tmp, fp)
    except Exception:
        pass


def _mask_api_key(raw_key: str) -> str:
    k = (raw_key or "").strip()
    if not k:
        return ""
    if len(k) <= 10:
        return "*" * len(k)
    return f"{k[:6]}...{k[-4:]}"


_QR_ALIAS_MAP = {
    "https://q.me-qr.com/fscso6sw": "RZMT001",
    "http://q.me-qr.com/fscso6sw": "RZMT001",
    "fscso6sw": "RZMT001",
}


def _extract_device_id(qr_raw: str, explicit_device_id: str = "") -> str:
    """Extract clean Billboard/Device ID from QR payload (plain, JSON, URL, or colon-delimited)."""
    exp = (explicit_device_id or "").strip()
    if exp:
        return exp
    raw = (qr_raw or "").strip()
    if not raw:
        return ""
    norm_alias = raw.lower().rstrip("/")
    if norm_alias in _QR_ALIAS_MAP or "q.me-qr.com/fscso6sw" in norm_alias:
        return "RZMT001"
    m_rzmt = re.search(r"\b(RZMT\d+[A-Z0-9_-]*)\b", raw, re.IGNORECASE)
    if m_rzmt:
        return m_rzmt.group(1).upper()
    if raw.startswith("{") and raw.endswith("}"):
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                for k in ("device_id", "deviceId", "qr_code", "qrCode", "id", "code", "assetCode"):
                    v = obj.get(k)
                    if isinstance(v, str) and v.strip():
                        return v.strip()
        except Exception:
            pass
    if raw.startswith(("http://", "https://")):
        try:
            parsed = urlparse(raw)
            if parsed.query:
                for part in parsed.query.split("&"):
                    if "=" in part:
                        qk, qv = part.split("=", 1)
                        if qk.strip().lower() in ("device_id", "deviceid", "qr_code", "qr", "code", "id") and qv.strip():
                            return qv.strip()
            seg = [s for s in (parsed.path or "").split("/") if s]
            if seg:
                return seg[-1].strip()
        except Exception:
            pass
    if ":" in raw:
        first = raw.split(":", 1)[0].strip()
        if first and len(first) <= 64:
            return first
    return raw


def _load_qr_activation_logs(force_refresh: bool = False) -> list[dict[str, Any]]:
    logs: Any = None
    try:
        logs = read_bucket_json(QR_ACTIVATION_LOGS_PATH, default=None, force_refresh=force_refresh)
    except Exception:
        logs = None
    if not isinstance(logs, list):
        logs = _qr_local_read("qr_activation_logs.json", [])
    clean = [x for x in (logs if isinstance(logs, list) else []) if isinstance(x, dict)]
    with _QR_ACT_LOCK:
        for row in clean:
            rid = str(row.get("request_id") or "").strip()
            if rid:
                _QR_USED_REQUEST_IDS.add(rid)
    return clean[:120]


def _save_qr_activation_logs(logs: list[dict[str, Any]]) -> None:
    trimmed = logs[:120]
    _qr_local_write("qr_activation_logs.json", trimmed)
    try:
        write_bucket_json(QR_ACTIVATION_LOGS_PATH, trimmed)
    except Exception:
        pass


def _append_qr_activation_log(entry: dict[str, Any]) -> None:
    with _QR_ACT_LOCK:
        logs = _load_qr_activation_logs(force_refresh=False)
        logs.insert(0, entry)
        _save_qr_activation_logs(logs)


def _update_qr_activation_log(request_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
    rid = (request_id or "").strip()
    if not rid:
        return None
    with _QR_ACT_LOCK:
        logs = _load_qr_activation_logs(force_refresh=False)
        updated: dict[str, Any] | None = None
        for idx, row in enumerate(logs):
            if str(row.get("request_id") or "").strip() == rid:
                updated = {**row, **patch}
                logs[idx] = updated
                break
        if updated is not None:
            _save_qr_activation_logs(logs)
        return updated


def _normalize_qr_endpoint_url(url: str) -> str:
    clean = (url or "").strip()
    if clean.lower().startswith("http://64.227.163.57"):
        return "https://" + clean[len("http://"):]
    return clean


def _derive_qr_urls(endpoint_url: str) -> tuple[str, str]:
    clean = _normalize_qr_endpoint_url(endpoint_url)
    if clean:
        try:
            p = urlparse(clean)
            if p.scheme and p.netloc:
                origin = f"{p.scheme}://{p.netloc}"
                return f"{origin}/health", f"{origin}/docs"
        except Exception:
            pass
    return _normalize_qr_endpoint_url(QR_ACTIVATION_HEALTH_URL), _normalize_qr_endpoint_url(QR_ACTIVATION_DOCS_URL)


_DEPRECATED_QR_API_KEYS = {"bb_qr_FvfuV0sykNMCauWDoL0xSLMAXTFoEhCysf0MBteiQoo"}


def _load_qr_activation_config() -> dict[str, Any]:
    raw_cfg: Any = None
    try:
        raw_cfg = read_bucket_json(QR_ACTIVATION_CONFIG_PATH, default=None, force_refresh=False)
    except Exception:
        raw_cfg = None
    local_cfg = _qr_local_read("qr_activation_config.json", {})
    cfg = raw_cfg if isinstance(raw_cfg, dict) else (local_cfg if isinstance(local_cfg, dict) else {})
    saved_endpoint = str(cfg.get("endpointUrl") or "").strip()
    endpoint = _normalize_qr_endpoint_url(saved_endpoint or QR_ACTIVATION_API_URL)
    saved_key = str(cfg.get("apiKey") or "").strip()
    key_deprecated = saved_key in _DEPRECATED_QR_API_KEYS
    api_key = QR_ACTIVATION_API_KEY if (not saved_key or key_deprecated) else saved_key
    timeout_val = max(5, _safe_int(cfg.get("timeout"), QR_ACTIVATION_TIMEOUT))
    updated_at = cfg.get("updatedAt") or ""
    if key_deprecated:
        updated_at = _ist_now_iso()
        upgraded = {
            "endpointUrl": endpoint,
            "apiKey": api_key,
            "timeout": timeout_val,
            "updatedAt": updated_at,
        }
        _qr_local_write("qr_activation_config.json", upgraded)
        try:
            write_bucket_json(QR_ACTIVATION_CONFIG_PATH, upgraded)
        except Exception:
            pass
    health_url, docs_url = _derive_qr_urls(endpoint)
    return {
        "endpointUrl": endpoint,
        "apiKey": api_key,
        "healthUrl": health_url,
        "docsUrl": docs_url,
        "timeout": timeout_val,
        "updatedAt": updated_at,
    }


def _save_qr_activation_config(endpoint_url: str, api_key: str | None = None, timeout_s: int | None = None) -> dict[str, Any]:
    clean_url = _normalize_qr_endpoint_url(endpoint_url)
    if clean_url and not (clean_url.startswith("https://") or clean_url.startswith("http://")):
        raise ValueError("Endpoint URL must start with https:// (or http:// for local testing).")
    existing = _load_qr_activation_config()
    final_key = existing["apiKey"] if api_key is None else api_key.strip()
    final_timeout = existing["timeout"] if timeout_s is None else max(5, min(_safe_int(timeout_s, QR_ACTIVATION_TIMEOUT), 60))
    now_iso = _ist_now_iso()
    saved: dict[str, Any] = {
        "endpointUrl": clean_url,
        "apiKey": final_key,
        "timeout": final_timeout,
        "updatedAt": now_iso,
    }
    _qr_local_write("qr_activation_config.json", saved)
    try:
        write_bucket_json(QR_ACTIVATION_CONFIG_PATH, saved)
    except Exception:
        pass
    return saved


def _generate_qr_request_id(preferred: str = "") -> str:
    """Return a guaranteed unique request ID to prevent duplicate captures."""
    global _QR_REQ_SEQ
    pref = (preferred or "").strip()
    with _QR_ACT_LOCK:
        if pref and pref not in _QR_USED_REQUEST_IDS:
            _QR_USED_REQUEST_IDS.add(pref)
            return pref
        ts_part = datetime.now(_IST_TZ).strftime("%Y%m%d%H%M%S")
        while True:
            _QR_REQ_SEQ += 1
            candidate = f"QR_REQ_{ts_part}_{_QR_REQ_SEQ:03d}_{secrets.token_hex(2).upper()}"
            if candidate not in _QR_USED_REQUEST_IDS:
                _QR_USED_REQUEST_IDS.add(candidate)
                return candidate


@app.route("/api/qr-activation/config", methods=["GET", "POST"])
def api_qr_activation_config():
    try:
        if request.method == "POST":
            body = request.get_json(silent=True) or {}
            if not isinstance(body, dict):
                return jsonify({"success": False, "error": "Invalid JSON body"}), 400
            endpoint = str(body.get("endpointUrl") if "endpointUrl" in body else body.get("url") or "").strip()
            has_key = "apiKey" in body or "api_key" in body
            raw_key: str | None = None
            if has_key:
                k_val = body.get("apiKey") if "apiKey" in body else body.get("api_key")
                k_str = str(k_val or "").strip()
                # Empty string only clears key if explicitly requested via clearKey
                if k_str or body.get("clearKey"):
                    raw_key = k_str
            t_val = body.get("timeout")
            t_int: int | None = None
            if t_val is not None and str(t_val).strip():
                t_int = int(str(t_val).strip())
            saved = _save_qr_activation_config(endpoint, api_key=raw_key, timeout_s=t_int)
            health_url, docs_url = _derive_qr_urls(saved["endpointUrl"])
            return jsonify({
                "success": True,
                "configured": bool(saved["endpointUrl"]),
                "endpointUrl": saved["endpointUrl"],
                "healthUrl": health_url,
                "docsUrl": docs_url,
                "apiKeyConfigured": bool(saved["apiKey"]),
                "apiKeyMasked": _mask_api_key(saved["apiKey"]),
                "timeout": saved["timeout"],
                "updatedAt": saved["updatedAt"],
                "supabaseBucket": SUPABASE_BUCKET,
            })

        cfg = _load_qr_activation_config()
        return jsonify({
            "success": True,
            "configured": bool(cfg["endpointUrl"]),
            "endpointUrl": cfg["endpointUrl"],
            "healthUrl": cfg["healthUrl"],
            "docsUrl": cfg["docsUrl"],
            "apiKeyConfigured": bool(cfg["apiKey"]),
            "apiKeyMasked": _mask_api_key(cfg["apiKey"]),
            "timeout": cfg["timeout"],
            "updatedAt": cfg["updatedAt"],
            "supabaseBucket": SUPABASE_BUCKET,
        })
    except ValueError as verr:
        return jsonify({"success": False, "error": str(verr)}), 400
    except Exception as err:
        return jsonify({"success": False, "error": str(err)}), 500


@app.route("/api/qr-activation/scan", methods=["POST"])
@app.route("/api/qr-activation/trigger", methods=["POST"])
def api_qr_activation_scan():
    """Automatically POST scanned Billboard QR code & unique request_id to the QR Activation API."""
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"success": False, "error": "Invalid JSON body"}), 400

    qr_code = str(body.get("qr_code") or body.get("qrCode") or body.get("code") or "").strip()
    explicit_dev = str(body.get("device_id") or body.get("deviceId") or "").strip()
    if not qr_code and not explicit_dev:
        return jsonify({"success": False, "error": "qr_code or device_id is required"}), 400

    parsed_qr = _tid.parse_qr_payload(qr_code)
    device_id = _extract_device_id(parsed_qr.get("deviceId") or qr_code or explicit_dev, explicit_dev or parsed_qr.get("deviceId") or "")
    if not qr_code:
        qr_code = device_id
    preferred_req_id = str(body.get("request_id") or body.get("requestId") or "").strip()
    campaign_id = _tid.normalize_id(body.get("campaignId") or body.get("campaign_id") or parsed_qr.get("campaignId") or "")
    job_code = _tid.canonical_job_code(campaign_id, body.get("jobCode") or body.get("job_code") or "") if campaign_id else str(body.get("jobCode") or body.get("job_code") or "").strip()
    req_agency_id = _tid.normalize_id(body.get("agencyId") or body.get("agencyCode") or body.get("agency_id") or parsed_qr.get("agencyId") or "")
    req_stakeholder_id = _tid.normalize_id(body.get("stakeholderId") or body.get("stakeholder_id") or parsed_qr.get("stakeholderId") or "")
    req_nizam_id = str(body.get("nizamId") or "").strip()
    req_stakeholder_email = str(body.get("stakeholderEmail") or body.get("email") or "").strip().lower()
    scan_source = str(body.get("source") or "camera").strip()
    force = bool(body.get("force", False))

    # Resolve & verify 3-module identity match: Agency ID <-> Campaign ID <-> Stakeholder ID <-> QR Code
    ws_match = load_workspace(force_refresh=False)
    st_users_match = load_stakeholder_users(force_refresh=False)
    matched_campaign_obj = None
    for c in (ws_match.get("campaigns") or []):
        if isinstance(c, dict) and _tid.normalize_id(c.get("id") or c.get("campaignId") or "") == campaign_id:
            matched_campaign_obj = c
            break
    if not req_stakeholder_id:
        pr_doc = load_stakeholder("proof-runner", force_refresh=False)
        req_stakeholder_id = _tid.normalize_id((pr_doc.get("profile") or {}).get("stakeholderId") or "")
    identity_match = _tid.verify_qr_identity_match(
        campaign=matched_campaign_obj,
        scanned_qr=qr_code,
        device_id=device_id,
        agency_id=req_agency_id,
        campaign_id=campaign_id,
        stakeholder_id=req_stakeholder_id,
        stakeholder_role="proof-runner",
        stakeholder_users=st_users_match,
    )
    resolved_agency_id = identity_match.get("agencyId") or req_agency_id
    resolved_agency_name = identity_match.get("agencyName") or ""
    resolved_agency_stk_id = identity_match.get("agencyStakeholderId") or ""
    resolved_stakeholder_id = identity_match.get("stakeholderId") or req_stakeholder_id
    resolved_qr_id = identity_match.get("qrId") or _tid.generate_qr_id(campaign_id, device_id)

    dedup_key = f"{device_id}|{qr_code}".lower()
    now_mono = time.time()
    with _QR_ACT_LOCK:
        prev_scan = _QR_LAST_SCAN_BY_DEVICE.get(dedup_key)
        if not force and prev_scan and (now_mono - prev_scan[1]) < 4.0:
            return jsonify({
                **prev_scan[2],
                "deduplicated": True,
                "message": f"Duplicate scan suppressed (already sent as {prev_scan[0]}).",
            }), 200

    request_id = _generate_qr_request_id(preferred_req_id)
    timestamp = _ist_now_iso()
    outbound_payload: dict[str, Any] = {
        "device_id": device_id,
        "request_id": request_id,
        "qr_code": qr_code,
        "timestamp": timestamp,
    }

    cfg = _load_qr_activation_config()
    endpoint_url = _normalize_qr_endpoint_url(str(cfg.get("endpointUrl") or ""))
    api_key = str(cfg.get("apiKey") or "").strip()
    timeout_s = max(5, _safe_int(cfg.get("timeout"), QR_ACTIVATION_TIMEOUT))

    if not endpoint_url:
        log_entry: dict[str, Any] = {
            **outbound_payload,
            "campaignId": campaign_id,
            "jobCode": job_code,
            "source": scan_source,
            "success": False,
            "configured": False,
            "status": "PENDING_CONFIG",
            "message": "QR scan captured with unique Request ID. Add the QR Activation HTTPS endpoint URL and X-API-Key to activate automatic camera capture.",
            "endpointUrl": "",
            "httpStatus": None,
            "capturedImageUrl": "",
            "createdAt": timestamp,
        }
        _append_qr_activation_log(log_entry)
        result: dict[str, Any] = {
            "success": False,
            "configured": False,
            "request_id": request_id,
            "device_id": device_id,
            "qr_code": qr_code,
            "timestamp": timestamp,
            "status": "PENDING_CONFIG",
            "message": log_entry["message"],
            "payload": outbound_payload,
            "supabaseBucket": SUPABASE_BUCKET,
        }
        with _QR_ACT_LOCK:
            _QR_LAST_SCAN_BY_DEVICE[dedup_key] = (request_id, now_mono, result)
        return jsonify(result), 200

    outbound_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if api_key:
        outbound_headers["X-API-Key"] = api_key

    def _post_qr_activation(target_dev: str, req_id: str):
        payload = {
            "device_id": target_dev,
            "request_id": req_id,
        }
        target_url = endpoint_url
        resp_obj = None
        for _hop in range(3):
            resp_obj = _get_session().post(
                target_url,
                headers=outbound_headers,
                json=payload,
                timeout=timeout_s,
                verify=True,
                allow_redirects=False,
            )
            if resp_obj.status_code in (301, 302, 307, 308):
                loc = (resp_obj.headers.get("Location") or "").strip()
                if loc:
                    from urllib.parse import urljoin
                    target_url = _normalize_qr_endpoint_url(urljoin(target_url, loc))
                    continue
            break
        assert resp_obj is not None
        return resp_obj

    api_status = "ERROR"
    api_ok = False
    api_message = ""
    http_status: int | None = None
    remote_body: Any = None
    err_detail = ""

    try:
        resp = _post_qr_activation(device_id, request_id)
        if resp.status_code in (400, 404, 422) and device_id.upper() != "RZMT001":
            retry_req_id = _generate_qr_request_id()
            resp = _post_qr_activation("RZMT001", retry_req_id)
            request_id = retry_req_id
            device_id = "RZMT001"
            outbound_payload["device_id"] = device_id
            outbound_payload["request_id"] = request_id
        http_status = resp.status_code
        try:
            remote_body = resp.json() if resp.text else {}
        except Exception:
            remote_body = {"raw": (resp.text or "")[:300]}

        if resp.status_code in (200, 201, 202) and isinstance(remote_body, dict):
            api_ok = bool(remote_body.get("success", True))
            default_st = "ACCEPTED" if resp.status_code == 202 else "PROCESSING"
            api_status = str(remote_body.get("status") or (default_st if api_ok else "FAILED")).upper()
            api_message = str(
                remote_body.get("message")
                or "QR scanned and IoT box triggered."
            )
            # Preserve remote request_id only if it matches or fallback to ours
            if remote_body.get("request_id"):
                outbound_payload["remote_request_id"] = str(remote_body["request_id"])
        elif resp.status_code in (200, 201, 202):
            api_ok = True
            api_status = "ACCEPTED" if resp.status_code == 202 else "PROCESSING"
            api_message = "QR scanned and IoT box triggered."
        else:
            api_ok = False
            api_status = f"HTTP_{resp.status_code}"
            if isinstance(remote_body, dict):
                api_message = str(
                    remote_body.get("message")
                    or remote_body.get("detail")
                    or remote_body.get("error")
                    or f"API returned HTTP {resp.status_code}"
                )
            else:
                api_message = f"API returned HTTP {resp.status_code}"
            err_detail = api_message
    except requests.Timeout:
        api_ok = False
        api_status = "TIMEOUT"
        api_message = f"QR Activation API timed out after {timeout_s}s."
        err_detail = api_message
    except Exception as exc:
        api_ok = False
        api_status = "NETWORK_ERROR"
        api_message = f"Could not reach QR Activation API: {exc}"
        err_detail = str(exc)

    log_entry = {
        "device_id": device_id,
        "request_id": request_id,
        "qr_code": qr_code,
        "qrId": resolved_qr_id,
        "timestamp": timestamp,
        "campaignId": campaign_id,
        "jobCode": job_code,
        "agencyId": resolved_agency_id,
        "agencyCode": resolved_agency_id,
        "agencyName": resolved_agency_name,
        "agencyStakeholderId": resolved_agency_stk_id,
        "stakeholderId": resolved_stakeholder_id,
        "nizamId": req_nizam_id or resolved_stakeholder_id,
        "stakeholderEmail": req_stakeholder_email,
        "identityMatch": identity_match,
        "identityMatched": bool(identity_match.get("matched")),
        "matchStatus": identity_match.get("status") or "LINKED",
        "source": scan_source,
        "success": api_ok,
        "configured": True,
        "status": api_status,
        "message": api_message,
        "endpointUrl": endpoint_url,
        "httpStatus": http_status,
        "remoteResponse": remote_body,
        "error": err_detail or None,
        "capturedImageUrl": "",
        "createdAt": timestamp,
    }
    with _QR_ACT_LOCK:
        local_logs = _qr_local_read("qr_activation_logs.json", [])
        if not isinstance(local_logs, list):
            local_logs = []
        local_logs.insert(0, log_entry)
        trimmed_logs = local_logs[:120]
        _QR_USED_REQUEST_IDS.add(request_id)
        _qr_local_write("qr_activation_logs.json", trimmed_logs)

    def _async_persist_qr_log(logs_snapshot: list[dict[str, Any]], evt_payload: dict[str, Any]) -> None:
        try:
            write_bucket_json(QR_ACTIVATION_LOGS_PATH, logs_snapshot)
            write_json_record("qr_activation_logs.json", logs_snapshot)
        except Exception:
            pass
        try:
            ws_cur = load_workspace(force_refresh=False)
            reg = _tid.rebuild_identity_registry(
                agency_accounts=_load_agency_accounts(force_refresh=False),
                workspace_agencies=ws_cur.get("agencies") if isinstance(ws_cur.get("agencies"), list) else [],
                stakeholder_users=load_stakeholder_users(force_refresh=False),
                campaigns=ws_cur.get("campaigns") if isinstance(ws_cur.get("campaigns"), list) else [],
                qr_logs=logs_snapshot,
                existing_registry=read_json_record("identity_registry.json", default={}, force_refresh=False),
            )
            write_json_record("identity_registry.json", reg)
            write_bucket_json("json_db/identity_registry.json", reg)
            if campaign_id:
                bw_cur = read_bucket_json("json_db/board_workflow.json", default={}, force_refresh=False)
                if isinstance(bw_cur, dict) and campaign_id in bw_cur and isinstance(bw_cur[campaign_id], dict):
                    camp_link = (reg.get("campaigns") or {}).get(campaign_id) or {}
                    bw_cur[campaign_id]["qrBinding"] = camp_link.get("qrBinding") or bw_cur[campaign_id].get("qrBinding") or {}
                    bw_cur[campaign_id]["identityMatch"] = camp_link.get("identityMatch") or identity_match
                    bw_cur[campaign_id]["agencyId"] = resolved_agency_id or bw_cur[campaign_id].get("agencyId") or ""
                    bw_cur[campaign_id]["updatedAt"] = _tid.utc_now_iso()
                    write_bucket_json("json_db/board_workflow.json", bw_cur)
        except Exception:
            pass
        try:
            append_workflow_event(evt_payload)
        except Exception:
            pass
        _notify_peer_modules([
            QR_ACTIVATION_LOGS_PATH,
            "records/qr_activation_logs.json",
            "records/identity_registry.json",
            "json_db/identity_registry.json",
            "json_db/board_workflow.json",
        ])

    threading.Thread(
        target=_async_persist_qr_log,
        args=(
            trimmed_logs,
            {
                "eventType": "QR_ACTIVATION_SCAN",
                "role": "proof-runner",
                "campaignId": campaign_id,
                "jobCode": job_code,
                "details": {
                    "device_id": device_id,
                    "request_id": request_id,
                    "qr_code": qr_code,
                    "qrId": resolved_qr_id,
                    "agencyId": resolved_agency_id,
                    "stakeholderId": resolved_stakeholder_id,
                    "identityMatched": bool(identity_match.get("matched")),
                    "matchStatus": identity_match.get("status"),
                    "status": api_status,
                    "success": api_ok,
                    "httpStatus": http_status,
                },
            },
        ),
        daemon=True,
    ).start()

    result = {
        "success": api_ok,
        "configured": True,
        "request_id": request_id,
        "device_id": device_id,
        "qr_code": qr_code,
        "qrId": resolved_qr_id,
        "campaignId": campaign_id,
        "jobCode": job_code,
        "agencyId": resolved_agency_id,
        "agencyName": resolved_agency_name,
        "agencyStakeholderId": resolved_agency_stk_id,
        "stakeholderId": resolved_stakeholder_id,
        "identityMatch": identity_match,
        "identityMatched": bool(identity_match.get("matched")),
        "matchStatus": identity_match.get("status"),
        "timestamp": timestamp,
        "status": api_status,
        "message": api_message,
        "httpStatus": http_status,
        "remoteResponse": remote_body,
        "payload": {
            "device_id": device_id,
            "request_id": request_id,
            "qr_code": qr_code,
            "timestamp": timestamp,
        },
        "supabaseBucket": SUPABASE_BUCKET,
    }
    with _QR_ACT_LOCK:
        _QR_LAST_SCAN_BY_DEVICE[dedup_key] = (request_id, now_mono, result)
    return jsonify(result), (200 if api_ok else 502)


@app.route("/api/qr-activation/logs", methods=["GET"])
def api_qr_activation_logs():
    try:
        device_filter = (request.args.get("device_id") or "").strip().lower()
        camp_filter = (request.args.get("campaignId") or "").strip()
        logs = _load_qr_activation_logs(force_refresh=False)
        if device_filter:
            logs = [x for x in logs if str(x.get("device_id") or "").lower() == device_filter]
        if camp_filter:
            logs = [x for x in logs if str(x.get("campaignId") or "") == camp_filter]
        return jsonify({"success": True, "count": len(logs), "logs": logs[:50]})
    except Exception as err:
        return jsonify({"success": False, "count": 0, "logs": [], "error": str(err)}), 500


@app.route("/api/qr-activation/health", methods=["GET"])
def api_qr_activation_health():
    """Probe the partner QR Activation API /health endpoint."""
    cfg = _load_qr_activation_config()
    health_url = _normalize_qr_endpoint_url(str(cfg.get("healthUrl") or QR_ACTIVATION_HEALTH_URL))
    docs_url = _normalize_qr_endpoint_url(str(cfg.get("docsUrl") or QR_ACTIVATION_DOCS_URL))
    if not health_url:
        return jsonify({"success": False, "healthy": False, "status": "unconfigured", "healthUrl": "", "docsUrl": docs_url}), 200
    t0 = time.time()
    try:
        r = requests.get(health_url, timeout=6, verify=True)
        latency_ms = int((time.time() - t0) * 1000)
        body = r.json() if r.text else {}
        if not isinstance(body, dict):
            body = {}
        st = str(body.get("status") or ("healthy" if r.ok else f"http_{r.status_code}")).lower()
        healthy = bool(r.ok and st in ("healthy", "ok", "up"))
        return jsonify({
            "success": True,
            "healthy": healthy,
            "status": st,
            "service": body.get("service") or "",
            "device_id": body.get("device_id") or "",
            "healthUrl": health_url,
            "docsUrl": docs_url,
            "latencyMs": latency_ms,
            "error": None if healthy else f"HTTP {r.status_code}",
        }), 200
    except Exception as err:
        return jsonify({
            "success": False,
            "healthy": False,
            "status": "unreachable",
            "service": "",
            "device_id": "",
            "healthUrl": health_url,
            "docsUrl": docs_url,
            "latencyMs": int((time.time() - t0) * 1000),
            "error": str(err),
        }), 200


@app.route("/api/qr-activation/check-capture", methods=["GET"])
def api_qr_activation_check_capture():
    """Poll partner /api/qr-activation/status/{request_id} first, then fall back to TaaraOS bucket scan."""
    req_id = (request.args.get("request_id") or "").strip()
    dev_id = (request.args.get("device_id") or "").strip()
    since_raw = (request.args.get("since") or "").strip()
    manual_flag = (request.args.get("manual") or "").strip().lower() in ("1", "true", "yes")
    if not req_id and not dev_id:
        return jsonify({"success": False, "captured": False, "error": "request_id or device_id is required"}), 400

    remote_status: Any = None
    r_st = ""
    if req_id:
        cfg = _load_qr_activation_config()
        endpoint_url = _normalize_qr_endpoint_url(str(cfg.get("endpointUrl") or "")).rstrip("/")
        api_key = str(cfg.get("apiKey") or "").strip()
        if endpoint_url:
            status_url = f"{endpoint_url}/status/{quote(req_id, safe='')}"
            hdrs = {"Accept": "application/json"}
            if api_key:
                hdrs["X-API-Key"] = api_key
            try:
                sr = requests.get(status_url, headers=hdrs, timeout=10, verify=True)
                if sr.ok and sr.text:
                    remote_status = sr.json()
                    if isinstance(remote_status, dict):
                        r_st = str(remote_status.get("status") or "").strip().upper()
                        r_img = str(
                            remote_status.get("image_url")
                            or remote_status.get("public_url")
                            or remote_status.get("url")
                            or ""
                        ).strip()
                        r_path = str(
                            remote_status.get("storage_path")
                            or remote_status.get("object_key")
                            or remote_status.get("path")
                            or ""
                        ).strip()
                        r_err = str(
                            remote_status.get("error")
                            or remote_status.get("detail")
                            or remote_status.get("message")
                            or ""
                        ).strip()
                        if r_st in ("SUCCESS", "COMPLETED", "CAPTURED") and (r_img or r_path):
                            final_img = r_img or f"{SUPABASE_PUBLIC_BASE}/{r_path.lstrip('/')}"
                            _update_qr_activation_log(req_id, {
                                "status": "SUCCESS",
                                "capturedImageUrl": final_img,
                                "capturedObjectKey": r_path,
                                "capturedAt": _ist_now_iso(),
                            })
                            return jsonify({
                                "success": True,
                                "captured": True,
                                "status": "SUCCESS",
                                "request_id": req_id,
                                "device_id": dev_id,
                                "imageUrl": final_img,
                                "objectKey": r_path,
                                "remoteStatus": remote_status,
                                "supabaseBucket": SUPABASE_BUCKET,
                            })
                        if r_st in ("FAILED", "ERROR"):
                            _update_qr_activation_log(req_id, {
                                "status": "FAILED",
                                "error": r_err or "Capture failed on device",
                            })
                            return jsonify({
                                "success": False,
                                "captured": False,
                                "status": "FAILED",
                                "request_id": req_id,
                                "device_id": dev_id,
                                "error": r_err or "Capture failed on device",
                                "remoteStatus": remote_status,
                                "supabaseBucket": SUPABASE_BUCKET,
                            })
                        if r_st in ("PENDING", "PROCESSING", "ACCEPTED", "QUEUED", "CAPTURING", "UPLOADING") and not manual_flag:
                            return jsonify({
                                "success": True,
                                "captured": False,
                                "status": r_st,
                                "request_id": req_id,
                                "device_id": dev_id,
                                "remoteStatus": remote_status,
                                "supabaseBucket": SUPABASE_BUCKET,
                            })
            except Exception as err:
                remote_status = {"pollError": str(err)}

    since_dt: datetime | None = None
    if since_raw:
        try:
            since_dt = datetime.fromisoformat(since_raw.replace("Z", "+00:00"))
        except Exception:
            since_dt = None

    try:
        idx = list_image_objects(force_refresh=True)
        raw_objs = idx.get("objects") if isinstance(idx, dict) else None
        objs = raw_objs if isinstance(raw_objs, list) else []
        req_tok = req_id.lower()
        dev_tok = dev_id.lower()

        matched_obj: dict[str, Any] | None = None
        for obj in objs:
            if not isinstance(obj, dict):
                continue
            key = str(obj.get("objectKey") or obj.get("key") or obj.get("name") or "")
            url = str(obj.get("url") or obj.get("publicUrl") or "")
            key_l = key.lower()
            is_req_match = bool(req_tok and req_tok in key_l)
            is_dev_match = bool(dev_tok and dev_tok in key_l)
            if not (is_req_match or is_dev_match):
                continue
            if not is_req_match and since_dt is not None:
                lm_raw = str(obj.get("lastModified") or obj.get("updatedAt") or obj.get("createdAt") or "")
                if lm_raw:
                    try:
                        lm_dt = datetime.fromisoformat(lm_raw.replace("Z", "+00:00"))
                        if lm_dt < since_dt:
                            continue
                    except Exception:
                        pass
            if url:
                matched_obj = {"url": url, "objectKey": key, "lastModified": obj.get("lastModified") or ""}
                break

        if matched_obj:
            if req_id:
                _update_qr_activation_log(req_id, {
                    "status": "SUCCESS",
                    "capturedImageUrl": matched_obj["url"],
                    "capturedObjectKey": matched_obj["objectKey"],
                    "capturedAt": _ist_now_iso(),
                })
                try:
                    _cur_logs = _load_qr_activation_logs(force_refresh=False)
                    write_json_record("qr_activation_logs.json", _cur_logs)
                    _ws_cap = load_workspace(force_refresh=False)
                    _reg_cap = _tid.rebuild_identity_registry(
                        agency_accounts=_load_agency_accounts(force_refresh=False),
                        workspace_agencies=_ws_cap.get("agencies") if isinstance(_ws_cap.get("agencies"), list) else [],
                        stakeholder_users=load_stakeholder_users(force_refresh=False),
                        campaigns=_ws_cap.get("campaigns") if isinstance(_ws_cap.get("campaigns"), list) else [],
                        qr_logs=_cur_logs,
                        existing_registry=read_json_record("identity_registry.json", default={}, force_refresh=False),
                    )
                    write_json_record("identity_registry.json", _reg_cap)
                    write_bucket_json("json_db/identity_registry.json", _reg_cap)
                    _notify_peer_modules([
                        QR_ACTIVATION_LOGS_PATH,
                        "records/qr_activation_logs.json",
                        "records/identity_registry.json",
                        "json_db/identity_registry.json",
                    ])
                except Exception:
                    pass
            return jsonify({
                "success": True,
                "captured": True,
                "status": "SUCCESS",
                "request_id": req_id,
                "device_id": dev_id,
                "imageUrl": matched_obj["url"],
                "objectKey": matched_obj["objectKey"],
                "lastModified": matched_obj["lastModified"],
                "supabaseBucket": SUPABASE_BUCKET,
            })

        return jsonify({
            "success": True,
            "captured": False,
            "status": r_st or "PROCESSING",
            "request_id": req_id,
            "device_id": dev_id,
            "remoteStatus": remote_status,
            "supabaseBucket": SUPABASE_BUCKET,
        })
    except Exception as err:
        return jsonify({
            "success": False,
            "captured": False,
            "status": "ERROR",
            "error": str(err),
        }), 500


_CLEAN_RESET_VERSION = "20261220_v2"
_CLEAN_RESET_MARKER = os.path.join(LOCAL_DATA_DIR, f".clean_reset_done_{_CLEAN_RESET_VERSION}")


def _pick_available_port(preferred_port: int) -> int:
    import socket

    candidates = [preferred_port] + [p for p in (5002, 5052, 8002, 8082) if p != preferred_port]
    for port in candidates:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.bind(("0.0.0.0", port))
            if port != preferred_port:
                print(f"[TAARAA Stakeholders] Port {preferred_port} unavailable/forbidden; starting on http://127.0.0.1:{port}")
            return port
        except OSError:
            continue
        finally:
            sock.close()
    return preferred_port


def _print_supabase_startup_status() -> None:
    try:
        secret_ok = _ensure_auth_probed()
    except Exception as err:
        print(f"[TAARAA Supabase] Could not reach {SUPABASE_URL}: {err}")
        return
    host = SUPABASE_URL.replace("https://", "")
    if secret_ok:
        print(f"[TAARAA Supabase] Connected to {host} with the secret key (read + write).")
    else:
        print("=" * 78)
        print(f"[TAARAA Supabase] WARNING: SUPABASE_SECRET_KEY is rejected by {host}.")
        print("  Live data is read from the public TaaraOS bucket; writes go to the shared")
        print("  local fallback store (Agency Brand/data/local_documents) until fixed.")
        print("  Fix: update SUPABASE_SECRET_KEY in Agency Brand/.env or _EMBEDDED_ENV_CONFIG in stakeholders/app.py,")
        print("       restart, and POST /api/db/sync-pending to flush queued documents.")
        print("=" * 78)


if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="TAARAA Stakeholders server")
    parser.add_argument("--reset-all", action="store_true", help="Erase all local & Supabase data.")
    cli_args, _ = parser.parse_known_args()
    if cli_args.reset_all:
        res = wipe_all_data(include_cloud=True, verbose=True)
        _mark_clean_reset_done()
        sys.exit(0 if res.get("success") else 1)

    _ensure_clean_reset_once()
    run_port = _pick_available_port(PORT)
    _print_supabase_startup_status()
    print(f"[TAARAA Stakeholders] Starting server on http://127.0.0.1:{run_port}")
    app.run(host="0.0.0.0", port=run_port, debug=True, use_reloader=False)
