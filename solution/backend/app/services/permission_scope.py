from fastapi import HTTPException
from sqlalchemy import func

from ..db import Order


def check_department(user, department):
    if user["role"] != "admin" and department != user["department"]:
        raise HTTPException(403, "department outside permission scope")


def scoped_orders(session, user, department):
    check_department(user, department)
    query = session.query(Order).order_by(Order.id)
    if user["role"] != "admin":
        query = query.filter(Order.department == user["department"])
    elif department:
        query = query.filter(Order.department == department)
    return query


def summarize(session, user, department):
    check_department(user, department)
    query = session.query(Order.department, func.count(Order.id), func.sum(Order.amount_cents), func.sum(Order.units))
    if user["role"] != "admin":
        query = query.filter(Order.department == user["department"])
    elif department:
        query = query.filter(Order.department == department)
    rows = query.group_by(Order.department).order_by(Order.department).all()
    return {"items": [{"department": d, "order_count": count, "gross_cents": gross, "units": units} for d, count, gross, units in rows], "total": sum(row[1] for row in rows)}
