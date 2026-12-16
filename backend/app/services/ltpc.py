from dataclasses import dataclass
from typing import Optional
from backend.app.db.models import LTPCConversionRule, SectionSubjectAssignment, Subject


@dataclass
class ResolvedLTPC:
    l: int
    t: int
    p: int
    c: int
    lecture_periods: int
    tutorial_periods: int
    practical_periods: int
    practical_block_size: int
    practical_blocks_count: int
    total_scheduled_periods: int
    status: str  # CONFIRMED | PENDING_CONFIRMATION
    note: str


def resolve_ltpc_requirements(
    l: int,
    t: int,
    p: int,
    c: int,
    rule: Optional[LTPCConversionRule],
    declared_total_hours: Optional[int] = None,
    weekly_lectures_override: Optional[int] = None,
    weekly_tutorials_override: Optional[int] = None,
    weekly_practicals_override: Optional[int] = None,
    practical_block_size_override: Optional[int] = None,
    is_confirmed: bool = True,
) -> ResolvedLTPC:
    """
    Converts L-T-P-C into weekly scheduled lecture/tutorial/practical periods
    using configurable institutional rules. Never equates C (credits) directly
    to weekly periods. Flags mismatches or unconfirmed rules as PENDING_CONFIRMATION.
    """
    l_mult = rule.lecture_multiplier if rule else 1
    t_mult = rule.tutorial_multiplier if rule else 1
    p_mult = rule.practical_multiplier if rule else 2
    default_block = rule.practical_block_size if rule else 2

    block_size = practical_block_size_override or default_block
    lec_periods = weekly_lectures_override if weekly_lectures_override is not None else (l * l_mult)
    tut_periods = weekly_tutorials_override if weekly_tutorials_override is not None else (t * t_mult)
    prac_periods = weekly_practicals_override if weekly_practicals_override is not None else (p * p_mult)

    total = lec_periods + tut_periods + prac_periods
    status = "CONFIRMED"
    notes: list[str] = []

    if not is_confirmed or (rule is not None and not rule.is_approved):
        status = "PENDING_CONFIRMATION"
        notes.append("Conversion rule or subject LTPC is marked unconfirmed.")

    if declared_total_hours is not None and declared_total_hours != total:
        # e.g., AUS24 Data Mining has L=2,P=1,C=3,Total Hours=5 vs standard 2+2=4
        if (
            weekly_lectures_override is None
            and weekly_tutorials_override is None
            and weekly_practicals_override is None
        ):
            status = "PENDING_CONFIRMATION"
            notes.append(
                f"Curriculum declared {declared_total_hours} weekly hours, "
                f"while active rule computes {total} periods ({lec_periods}L+{tut_periods}T+{prac_periods}P)."
            )

    if prac_periods > 0 and block_size > 1 and prac_periods % block_size != 0:
        status = "PENDING_CONFIRMATION"
        notes.append(
            f"Practical periods ({prac_periods}) not evenly divisible by block size ({block_size})."
        )

    blocks_count = (prac_periods // block_size) if (prac_periods > 0 and block_size > 0) else 0
    return ResolvedLTPC(
        l=l,
        t=t,
        p=p,
        c=c,
        lecture_periods=lec_periods,
        tutorial_periods=tut_periods,
        practical_periods=prac_periods,
        practical_block_size=block_size,
        practical_blocks_count=blocks_count,
        total_scheduled_periods=total,
        status=status,
        note=" ".join(notes) if notes else "Converted using approved LTPC rule.",
    )


def resolve_assignment_sessions(
    assignment: SectionSubjectAssignment,
    subject: Subject,
    rule: Optional[LTPCConversionRule],
) -> ResolvedLTPC:
    """
    Resolves exact weekly L/T/P sessions for a SectionSubjectAssignment,
    preserving backwards compatibility with legacy `weekly_hours` records in timetable.db.
    """
    has_explicit_ltp_overrides = any(
        x is not None
        for x in (
            assignment.lecture_hours_override,
            assignment.tutorial_hours_override,
            assignment.practical_hours_override,
        )
    )
    has_subject_ltp_counts = any(
        x is not None
        for x in (subject.weekly_lectures, subject.weekly_tutorials, subject.weekly_practicals)
    )

    if has_explicit_ltp_overrides:
        lec = assignment.lecture_hours_override or 0
        tut = assignment.tutorial_hours_override or 0
        prac = assignment.practical_hours_override or 0
        blk = assignment.practical_block_size or subject.practical_block_size or 2
        return resolve_ltpc_requirements(
            l=subject.lecture_credits,
            t=subject.tutorial_credits,
            p=subject.practical_credits,
            c=subject.total_credits,
            rule=rule,
            weekly_lectures_override=lec,
            weekly_tutorials_override=tut,
            weekly_practicals_override=prac,
            practical_block_size_override=blk,
            is_confirmed=subject.ltpc_confirmed,
        )

    if has_subject_ltp_counts:
        lec = subject.weekly_lectures or 0
        tut = subject.weekly_tutorials or 0
        prac = subject.weekly_practicals or 0
        blk = assignment.practical_block_size or subject.practical_block_size or 2
        return resolve_ltpc_requirements(
            l=subject.lecture_credits,
            t=subject.tutorial_credits,
            p=subject.practical_credits,
            c=subject.total_credits,
            rule=rule,
            weekly_lectures_override=lec,
            weekly_tutorials_override=tut,
            weekly_practicals_override=prac,
            practical_block_size_override=blk,
            is_confirmed=subject.ltpc_confirmed,
        )

    # Legacy fallback: preserve assignment.weekly_hours directly as theory/tutorial hours
    # unless subject explicitly requires lab
    blk = assignment.practical_block_size or subject.practical_block_size or 2
    if subject.requires_lab and assignment.weekly_hours >= blk:
        prac = blk
        lec = assignment.weekly_hours - prac
    else:
        lec = assignment.weekly_hours
        prac = 0

    return resolve_ltpc_requirements(
        l=subject.lecture_credits,
        t=subject.tutorial_credits,
        p=subject.practical_credits,
        c=subject.total_credits,
        rule=rule,
        weekly_lectures_override=lec,
        weekly_tutorials_override=0,
        weekly_practicals_override=prac,
        practical_block_size_override=blk,
        is_confirmed=subject.ltpc_confirmed,
    )
