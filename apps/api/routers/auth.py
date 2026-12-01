"""Sign-in, onboarding, settings, portfolio uploads, memory viewer, connected accounts."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile
from fastapi.responses import RedirectResponse

from agent.memory.store import forget, list_memory
from apps.api.auth import security, token_store, upwork_oauth
from apps.api.auth.security import COOKIE, SESSION_HOURS, current_user
from apps.api.schemas.models import CaseStudyIn, LoginIn, SettingsIn, SignupIn, UserOut
from rag.ingest import upload
from rag.ingest.loaders import PERSONAS, load_items, load_profile

router = APIRouter(prefix="/api", tags=["auth"])
TEMPLATES = ["fullstack_dev", "ml_engineer", "data_analyst"]


def _set_cookie(resp: Response, uid: str):
    resp.set_cookie(COOKIE, security.make_session(uid), httponly=True, samesite="lax",
                    max_age=SESSION_HOURS * 3600, secure=False)


@router.get("/personas")
def personas() -> list[dict]:
    return [{"id": p, **{k: load_profile(p).get(k) for k in ("name", "title")}}
            for p in TEMPLATES if (PERSONAS / p).exists()]


@router.post("/auth/signup", response_model=UserOut)
def signup(body: SignupIn, resp: Response):
    if body.persona not in TEMPLATES:
        raise HTTPException(422, "unknown persona")
    user = security.create_user(body.email, body.password, body.persona)
    if body.own_profile:  # private persona folder seeded from the template's profile
        pid = upload.own_profile_dir(user["id"], body.persona)
        user = security.update_settings(user["id"], pid, {})
    _set_cookie(resp, user["id"])
    return user


@router.post("/auth/login", response_model=UserOut)
def login(body: LoginIn, resp: Response):
    user = security.authenticate(body.email, body.password)
    if not user:
        raise HTTPException(401, "wrong email or password")
    _set_cookie(resp, user["id"])
    return user


@router.post("/auth/logout")
def logout(resp: Response):
    resp.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: dict = Depends(current_user)):
    return user


@router.put("/settings", response_model=UserOut)
def put_settings(body: SettingsIn, user: dict = Depends(current_user)):
    if body.persona and body.persona not in TEMPLATES and body.persona != user["persona"]:
        raise HTTPException(422, "unknown persona")
    return security.update_settings(user["id"], body.persona,
                                    body.model_dump(exclude={"persona"}))


# ---------------- portfolio ----------------
@router.get("/portfolio")
def portfolio(user: dict = Depends(current_user)) -> list[dict]:
    return [{k: it.get(k) for k in ("id", "type", "title", "skills", "date", "client_industry")}
            for it in load_items(user["persona"])]


def _own_persona(user: dict) -> str:
    if not user["persona"].startswith("user_"):  # never edit the shared template personas
        pid = upload.own_profile_dir(user["id"], user["persona"])
        security.update_settings(user["id"], pid, {})
        import shutil
        src = PERSONAS / user["persona"]
        for sub in ("case_studies", "repos"):
            if (src / sub).exists() and not any((PERSONAS / pid / sub).glob("*")):
                shutil.copytree(src / sub, PERSONAS / pid / sub, dirs_exist_ok=True)
        for f in ("cv.md", "reviews.json", "proposals.json"):
            if (src / f).exists() and not (PERSONAS / pid / f).exists():
                shutil.copy(src / f, PERSONAS / pid / f)
        return pid
    return user["persona"]


@router.post("/portfolio/case-studies")
def add_case_study(body: CaseStudyIn, user: dict = Depends(current_user)):
    return upload.add_case_study(_own_persona(user), body.title, body.text, body.skills,
                                 body.client_industry, body.date)


@router.post("/portfolio/cv")
async def add_cv(file: UploadFile = File(...), user: dict = Depends(current_user)):
    try:
        return upload.set_cv(_own_persona(user), file.filename or "cv.md", await file.read())
    except ValueError as e:
        raise HTTPException(415, str(e)) from e


@router.delete("/portfolio/{item_id}")
def delete_item(item_id: str, user: dict = Depends(current_user)):
    try:
        return upload.delete_item(_own_persona(user), item_id)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


# ---------------- memory viewer ----------------
@router.get("/memory")
def memory(user: dict = Depends(current_user)) -> dict:
    return list_memory(user["id"])


@router.delete("/memory/{namespace}/{key}")
def delete_memory(namespace: str, key: str, user: dict = Depends(current_user)):
    if namespace not in {"style", "outcome"}:
        raise HTTPException(422, "namespace must be style or outcome")
    forget(user["id"], namespace, key)
    return {"deleted": key}


# ---------------- connected accounts (Upwork OAuth 2.1) ----------------
@router.get("/upwork/status")
def upwork_status(user: dict = Depends(current_user)) -> dict:
    return {**upwork_oauth.status(user["id"]),
            "connected": token_store.connected(user["id"], "upwork")}


@router.post("/upwork/connect")
async def upwork_connect(user: dict = Depends(current_user)) -> dict:
    try:
        return {"authorize_url": await upwork_oauth.start_connect(user["id"])}
    except Exception as e:
        raise HTTPException(502, f"could not start Upwork OAuth: {type(e).__name__}") from e


@router.get("/upwork/callback")
def upwork_callback(code: str, state: str):
    ok = upwork_oauth.finish_connect(code, state)
    return RedirectResponse(f"/settings?upwork={'connected' if ok else 'failed'}")


@router.delete("/upwork")
def upwork_disconnect(user: dict = Depends(current_user)):
    token_store.delete(user["id"], "upwork")
    return {"connected": False}
