import { ChevronRight, Flag, UserCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { cx, formatMarks, percentTone, timeAgo, toneSoft } from "../../lib/format";
import type { AttemptListItem } from "../../lib/types";
import { Badge } from "../ui/primitives";
import { VerdictBadge } from "./EvaluationResult";

export function AttemptList({ attempts, base, showStudent = false }: { attempts: AttemptListItem[]; base: string; showStudent?: boolean }) {
  return (
    <ul className="-mx-2 divide-y divide-line">
      {attempts.map((a) => (
        <li key={a.id}>
          <Link to={`${base}/${a.id}`} className="group flex items-center gap-4 rounded-xl px-2 py-3.5 transition hover:bg-surface-2/70">
            <span className={cx("grid h-12 w-14 shrink-0 place-items-center rounded-2xl font-mono text-[1rem] font-bold", toneSoft[percentTone(a.percentage)])}>
              {a.percentage === null ? "—" : `${Math.round(a.percentage)}%`}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-[1rem] font-semibold text-ink group-hover:text-brand">{a.question}</p>
              <div className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1.5 text-[0.875rem] text-muted">
                {showStudent && a.student_name && <span className="font-semibold text-ink-2">{a.student_name}</span>}
                <VerdictBadge verdict={a.verdict} />
                {a.topic && <span className="hidden @lg:inline">{a.topic}</span>}
                <span className="hidden @xl:inline">· {a.assignment_title ?? "Practice"}</span>
                <span>· {formatMarks(a.marks, a.max_marks)} marks</span>
                <span>· {timeAgo(a.created_at)}</span>
                {a.needs_review && !a.reviewed && <Badge tone="warn"><Flag className="size-3" /> Needs review</Badge>}
                {a.reviewed && <Badge tone="brand"><UserCheck className="size-3" /> Reviewed</Badge>}
              </div>
            </div>
            <ChevronRight className="size-5 shrink-0 text-muted transition group-hover:translate-x-0.5 group-hover:text-brand" />
          </Link>
        </li>
      ))}
    </ul>
  );
}
