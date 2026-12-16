"""Registro de modelos para que o Alembic veja todo o metadata."""

from app.models.academic import Course, CourseClass
from app.models.attendance import (
    AttendanceHistory,
    AttendanceRecord,
    AttendanceSession,
)
from app.models.enrollment import (
    Enrollment,
    EnrollmentClassPeriod,
    EnrollmentHistory,
    EnrollmentStatusPeriod,
)
from app.models.finance import (
    Invoice,
    Payment,
    PaymentReversal,
    Receipt,
    ReceiptSequence,
)
from app.models.foundation import AppSetting, AuditLog
from app.models.people import Guardian, Student, StudentGuardian, Teacher

__all__ = [
    "AppSetting",
    "AttendanceHistory",
    "AttendanceRecord",
    "AttendanceSession",
    "AuditLog",
    "Course",
    "CourseClass",
    "Enrollment",
    "EnrollmentClassPeriod",
    "EnrollmentHistory",
    "EnrollmentStatusPeriod",
    "Guardian",
    "Invoice",
    "Payment",
    "PaymentReversal",
    "Receipt",
    "ReceiptSequence",
    "Student",
    "StudentGuardian",
    "Teacher",
]
