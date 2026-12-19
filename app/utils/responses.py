"""Consistent JSON response helpers.

Success: {"success": true,  "message": str, "data": any, "meta": {...}?}
Error:   {"success": false, "message": str, "code": str, "errors": {...}?}
"""
from flask import jsonify


def success(data=None, message="OK", status=200, meta=None):
    body = {"success": True, "message": message, "data": data}
    if meta is not None:
        body["meta"] = meta
    return jsonify(body), status


def created(data=None, message="Created"):
    return success(data, message, 201)


def error(message="Error", status=400, code="BAD_REQUEST", errors=None):
    body = {"success": False, "message": message, "code": code}
    if errors:
        body["errors"] = errors
    return jsonify(body), status
