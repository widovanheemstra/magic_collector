"""Login, logout, change password and (when allowed) sign-up. Rules: ``web/auth.py``."""

from urllib.parse import urlsplit

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, session
from flask.typing import ResponseReturnValue
from flask_login import current_user, login_required, login_user, logout_user
from pydantic import ValidationError

from magic_collector import db
from magic_collector.config import Settings
from magic_collector.repositories import users
from magic_collector.schemas.requests import (
    ChangePasswordForm,
    LoginForm,
    SignupForm,
    field_errors,
)
from magic_collector.services import accounts
from magic_collector.services.errors import ServiceError
from magic_collector.web import limits
from magic_collector.web.auth import AccountUser, current_owner_id

bp = Blueprint("accounts", __name__)


def _settings() -> Settings:
    settings: Settings = current_app.config["SETTINGS"]
    return settings


def safe_next(target: str | None, fallback: str = "/") -> str:
    """``target`` when it is a path on this site, else ``fallback`` (no open redirect)."""
    if not target:
        return fallback
    parts = urlsplit(target)
    if parts.scheme or parts.netloc or not target.startswith("/") or target.startswith("//"):
        return fallback
    if "\\" in target:
        return fallback
    return target


def _errors(exc: ValidationError) -> list[str]:
    return [f"{error.field}: {error.message}" for error in field_errors(exc)]


def _sign_in(user: AccountUser) -> None:
    # A fresh session on login, so nothing from before the login carries over.
    session.clear()
    login_user(user)


@bp.route("/login", methods=["GET", "POST"])
@limits.login
def login() -> ResponseReturnValue:
    """Show the login form, or check the credentials and sign in."""
    if _settings().single_user or current_user.is_authenticated:
        return redirect(safe_next(request.args.get("next")))
    if request.method == "GET":
        return render_template("login.html", next=request.args.get("next", ""), username="")
    raw_next = request.form.get("next", "")
    try:
        form = LoginForm.model_validate(request.form.to_dict())
    except ValidationError:
        return _login_failed(request.form.get("username", ""), raw_next)
    try:
        user = accounts.authenticate(db.get_session(), form.username, form.password)
    except accounts.LoginFailed:
        return _login_failed(form.username, raw_next)
    db.get_session().commit()
    _sign_in(AccountUser(user))
    return redirect(safe_next(form.next))


def _login_failed(username: str, next_url: str) -> ResponseReturnValue:
    return (
        render_template(
            "login.html", error=accounts.LOGIN_FAILED, next=next_url, username=username[:64]
        ),
        401,
    )


@bp.route("/logout", methods=["POST"])
def logout() -> ResponseReturnValue:
    """Sign out and clear the session."""
    logout_user()
    session.clear()
    if _settings().single_user:
        return redirect("/")
    return redirect("/login")


@bp.route("/account/password", methods=["GET", "POST"])
@login_required
def change_password() -> ResponseReturnValue:
    """Change the signed-in user's password (needs the current one)."""
    if request.method == "GET":
        return render_template("account_password.html")
    try:
        form = ChangePasswordForm.model_validate(request.form.to_dict())
    except ValidationError as exc:
        return render_template("account_password.html", errors=_errors(exc)), 400
    session_db = db.get_session()
    user = users.get(session_db, current_owner_id())
    if user is None:
        abort(404)
    try:
        accounts.change_password(session_db, user, form.current, form.password)
    except ServiceError as error:
        return render_template("account_password.html", errors=[error.message]), error.status
    session_db.commit()
    flash("Your password was changed.", "success")
    return redirect("/account/password")


@bp.route("/signup", methods=["GET", "POST"])
@limits.login
def signup() -> ResponseReturnValue:
    """Create an account (only when ``ALLOW_SIGNUP`` is on and not in single-user mode)."""
    settings = _settings()
    if not settings.allow_signup or settings.single_user:
        abort(404)
    if request.method == "GET":
        return render_template("signup.html", username="", email="")
    data = request.form.to_dict()
    try:
        form = SignupForm.model_validate(data)
    except ValidationError as exc:
        return _signup_failed(_errors(exc), data)
    session_db = db.get_session()
    try:
        user = accounts.create_user(session_db, form.username, form.password, email=form.email)
    except ServiceError:
        # Generic: do not confirm which usernames exist.
        return _signup_failed(["That username cannot be used. Pick another one."], data)
    session_db.commit()
    _sign_in(AccountUser(user))
    return redirect("/")


def _signup_failed(errors: list[str], data: dict[str, str]) -> ResponseReturnValue:
    return (
        render_template(
            "signup.html",
            errors=errors,
            username=data.get("username", "")[:64],
            email=data.get("email", "")[:254],
        ),
        400,
    )
