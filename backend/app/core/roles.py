from enum import Enum
from fastapi import Depends, Header, HTTPException, status


class UserRole(str, Enum):
    HOD_ADMIN = "HOD_ADMIN"
    COORDINATOR = "COORDINATOR"
    FACULTY = "FACULTY"
    PROCTOR = "PROCTOR"


ROLE_PERMISSIONS: dict[UserRole, set[str]] = {
    UserRole.HOD_ADMIN: {
        "view_all",
        "manage_master_data",
        "import_data",
        "configure_rules",
        "manage_allocations",
        "generate_timetable",
        "edit_timetable",
        "lock_periods",
        "request_approval",
        "approve_publish",
        "export_reports",
    },
    UserRole.COORDINATOR: {
        "view_all",
        "manage_allocations",
        "configure_rules",
        "generate_timetable",
        "edit_timetable",
        "lock_periods",
        "request_approval",
        "export_reports",
    },
    UserRole.FACULTY: {
        "view_faculty_own",
        "view_published",
        "export_reports",
    },
    UserRole.PROCTOR: {
        "view_sections",
        "view_published",
        "export_reports",
    },
}


def get_current_role(x_user_role: str | None = Header(default="HOD_ADMIN", alias="X-User-Role")) -> UserRole:
    if not x_user_role:
        return UserRole.HOD_ADMIN
    try:
        return UserRole(x_user_role.strip().upper())
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid X-User-Role '{x_user_role}'. Must be one of {[r.value for r in UserRole]}",
        ) from exc


def require_permission(permission: str):
    def _checker(role: UserRole = Depends(get_current_role)) -> UserRole:
        if permission not in ROLE_PERMISSIONS[role]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{role.value}' lacks permission '{permission}'.",
            )
        return role

    return _checker
