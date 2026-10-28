"""Who is logged in: the header and step 1 of the request form show it. Also answers for
accounts that are still PENDING (the website then shows "your account is being checked")."""

from __future__ import annotations

import psycopg
from fastapi import APIRouter, Depends, Request

from common.contracts.messages import AuthContext, Me
from quote_api.deps import get_db, require_user
from quote_api.routers.quotes import ERRORS

router = APIRouter(prefix="/api/v1", tags=["account"])


@router.get("/me", response_model=Me, responses=ERRORS, summary="The logged-in user")
def get_me(
    request: Request,
    auth: AuthContext = Depends(require_user),
    conn: psycopg.Connection = Depends(get_db, scope="function"),
) -> Me:
    row = conn.execute(
        "SELECT u.user_id, u.name, u.role, u.customer_id, c.name, u.email::text, u.status "
        "FROM app.web_user AS u LEFT JOIN ref.customer AS c "
        "ON c.customer_no = u.customer_id AND c.is_current WHERE u.user_id = %s",
        (auth.user_id,),
    ).fetchone()
    user_id, name, role, customer_id, customer_name, email, status = row
    return Me(
        user_id=user_id,
        name=name,
        role=role,
        customer_id=customer_id,
        customer_name=customer_name,
        email=email,
        status=status,
    )
