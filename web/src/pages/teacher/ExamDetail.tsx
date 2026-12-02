import { ArrowLeft, Download, FileArchive, Loader2, Trash2, Upload, XCircle } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ExamInsights } from "../../components/evaluation/ExamInsights";
import { Meter } from "../../components/ui/charts";
import { Modal, useToast } from "../../components/ui/overlay";
import { Alert, Badge, Button, Card, CardHeader, EmptyState, ErrorState, PageHeader, PageSkeleton } from "../../components/ui/primitives";
import { api, download } from "../../lib/api";
import { cx, formatDate, formatMarks, percentTone, toneSoft, toneText } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";
import type { ExamSubmission, ExamSummary, Job } from "../../lib/types";

export default function ExamDetail() {
  const { examId } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const exam = useApi<ExamSummary>(`/api/exams/${examId}`);
  const subs = useApi<{ submissions: ExamSubmission[] }>(`/api/exams/${examId}/submissions`);
  const [job, setJob] = useState<Job | null>(null);
  const [uploading, setUploading] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [refreshKey, setRefreshKey] = useState(0);
  const fileRef = useRef<HTMLInputElement>(null);
  useDocumentTitle(exam.data?.title ?? "Exam");

  // Poll the grading job until it finishes, then refresh the submissions.
  const reloadSubs = subs.reload;
  useEffect(() => {
    if (!job || !["queued", "running"].includes(job.status)) return;
    const timer = setTimeout(async () => {
      try {
        const next = await api.get<Job>(`/api/jobs/${job.id}?include_result=false`);
        setJob(next);
        if (!["queued", "running"].includes(next.status)) {
          reloadSubs();
          setRefreshKey((k) => k + 1);
        }
      } catch {
        /* keep polling */
      }
    }, 2000);
    return () => clearTimeout(timer);
  }, [job, reloadSubs]);

  async function upload(file: File) {
    setUploading(true);
    const form = new FormData();
    form.append("file", file);
    try {
      setJob(await api.upload<Job>(`/api/exams/${examId}/jobs/sheets-zip`, form));
      toast("Upload received — grading in the background.", "info");
    } catch (err) {
      toast((err as Error).message, "bad");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function get(path: string, name: string) {
    try { await download(path, name); } catch (err) { toast((err as Error).message, "bad"); }
  }

  async function remove() {
    try {
      await api.del(`/api/exams/${examId}`);
      toast("Exam deleted.");
      navigate("/teach/exams");
    } catch (err) {
      toast((err as Error).message, "bad");
    }
  }

  if (exam.loading) return <PageSkeleton />;
  if (exam.error || !exam.data) return <ErrorState message={exam.error ?? "Not found"} onRetry={exam.reload} />;
  const e = exam.data;
  const list = subs.data?.submissions ?? [];
  const running = job && ["queued", "running"].includes(job.status);

  return (
    <>
      <Link to="/teach/exams" className="mb-4 inline-flex items-center gap-1.5 text-sm text-muted hover:text-ink"><ArrowLeft className="size-4" /> Exams</Link>
      <PageHeader title={e.title} subtitle={`${e.subject ?? "No subject"} · ${e.questions?.length ?? 0} questions · ${e.total_marks} marks`}
        actions={<>
          <Button variant="secondary" disabled={!list.length} onClick={() => get(`/api/exams/${examId}/gradebook.csv`, "gradebook.csv")} icon={<Download className="size-4" />}>Gradebook CSV</Button>
          <Button variant="secondary" disabled={!list.length} onClick={() => get(`/api/exams/${examId}/report-cards.zip`, "report-cards.zip")} icon={<FileArchive className="size-4" />}>Report cards</Button>
          <Button variant="ghost" onClick={() => setConfirmDelete(true)} aria-label="Delete exam" icon={<Trash2 className="size-4" />} />
        </>} />

      <Card className="mb-6">
        <CardHeader title="Grade a class" subtitle="Upload one ZIP. Each file is one student, named like R01_Asha_Rao.pdf (or .jpg, .png, .txt). Answers are labelled Q1, Q2…" />
        <input ref={fileRef} type="file" accept=".zip,application/zip" className="sr-only" id="zip" onChange={(ev) => ev.target.files?.[0] && upload(ev.target.files[0])} />
        <label htmlFor="zip" className={cx("flex cursor-pointer flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-line px-6 py-10 text-center transition hover:border-brand/60 hover:bg-brand-soft/40",
          (uploading || running) && "pointer-events-none opacity-60")}>
          {uploading ? <Loader2 className="size-6 animate-spin text-brand" /> : <Upload className="size-6 text-brand" />}
          <span className="font-semibold text-ink">{uploading ? "Uploading…" : "Choose a ZIP of answer sheets"}</span>
          <span className="text-xs text-muted">Scanned sheets are read with OCR; check flagged answers afterwards.</span>
        </label>
        {job && (
          <div className="mt-4 rounded-xl border border-line p-4">
            <div className="flex items-center justify-between gap-3 text-sm">
              <span className="font-medium text-ink">{job.label}</span>
              <Badge tone={job.status === "completed" ? "ok" : job.status === "failed" ? "bad" : job.status === "cancelled" ? "neutral" : "info"}>{job.status}</Badge>
            </div>
            <Meter value={job.progress.percent} max={100} tone="brand" className="mt-3" label="Grading progress" />
            <p className="mt-2 text-xs text-muted">{job.progress.done} / {job.progress.total} sheets</p>
            {job.error && <Alert tone="bad" className="mt-3">{job.error}</Alert>}
            {running && (
              <Button variant="ghost" size="sm" className="mt-2" icon={<XCircle className="size-4" />}
                onClick={async () => { try { await api.post(`/api/jobs/${job.id}/cancel`); toast("Cancelling…", "info"); } catch (err) { toast((err as Error).message, "bad"); } }}>Cancel</Button>
            )}
          </div>
        )}
      </Card>

      <Card padded={false}>
        <div className="p-5 sm:p-6 sm:pb-4"><CardHeader title={`Answer sheets (${list.length})`} /></div>
        {subs.loading ? <p className="px-6 pb-6 text-sm text-muted">Loading…</p> : list.length === 0 ? (
          <div className="px-6 pb-6"><EmptyState icon={<FileArchive className="size-5" />} title="No answer sheets yet">Upload a ZIP above to grade the class.</EmptyState></div>
        ) : (
          <>
          <ul className="divide-y divide-line border-t border-line @3xl:hidden">
            {list.map((s) => (
              <li key={s.id} className="flex items-center gap-4 px-5 py-4">
                <span className={cx("grid h-12 w-14 shrink-0 place-items-center rounded-2xl font-mono text-[1rem] font-bold", toneSoft[percentTone(s.percentage)])}>{Math.round(s.percentage)}%</span>
                <div className="min-w-0 flex-1">
                  <p className="truncate font-semibold text-ink">{s.student?.name ?? "Unknown"} <span className="font-normal text-muted">{s.student?.roll_number}</span></p>
                  <p className="text-xs text-muted">{formatMarks(s.total_marks)} / {s.max_total} marks · grade {s.grade}</p>
                  <div className="mt-1.5 flex flex-wrap gap-1.5">
                    {s.needs_review_count > 0 && <Badge tone="warn">{s.needs_review_count} to review</Badge>}
                    {s.unanswered_count > 0 && <Badge tone="neutral">{s.unanswered_count} blank</Badge>}
                  </div>
                </div>
                <button onClick={() => get(`/api/submissions/${s.id}/report.pdf`, `report-${(s.student?.name ?? s.id).replace(/\s+/g, "_")}.pdf`)} className="shrink-0 text-xs font-semibold text-brand">PDF</button>
              </li>
            ))}
          </ul>
          <div className="hidden @3xl:block">
            <table className="w-full text-sm">
              <thead className="border-y border-line bg-surface-2/60 text-left text-xs font-bold uppercase tracking-wider text-muted">
                <tr><th className="px-5 py-3 font-semibold">Student</th><th className="px-3 py-3 font-semibold">Marks</th><th className="px-3 py-3 font-semibold">Grade</th>
                  <th className="px-3 py-3 font-semibold">Flags</th><th className="px-5 py-3 font-semibold">Submitted</th><th className="px-5 py-3" /></tr>
              </thead>
              <tbody className="divide-y divide-line">
                {list.map((s) => (
                  <tr key={s.id}>
                    <td className="px-5 py-3"><p className="font-medium text-ink">{s.student?.name ?? "Unknown"}</p>{s.student?.roll_number && <p className="text-xs text-muted">{s.student.roll_number}</p>}</td>
                    <td className="px-3 py-3"><span className={cx("font-mono font-semibold", toneText[percentTone(s.percentage)])}>{formatMarks(s.total_marks)}</span><span className="text-muted"> / {s.max_total} ({Math.round(s.percentage)}%)</span></td>
                    <td className="px-3 py-3 font-semibold">{s.grade}</td>
                    <td className="px-3 py-3"><div className="flex gap-1.5">
                      {s.needs_review_count > 0 && <Badge tone="warn">{s.needs_review_count} to review</Badge>}
                      {s.unanswered_count > 0 && <Badge tone="neutral">{s.unanswered_count} blank</Badge>}
                    </div></td>
                    <td className="px-5 py-3 text-muted">{formatDate(s.created_at)}</td>
                    <td className="px-5 py-3 text-right">
                      <button onClick={() => get(`/api/submissions/${s.id}/report.pdf`, `report-${(s.student?.name ?? s.id).replace(/\s+/g, "_")}.pdf`)} className="text-xs font-semibold text-brand">PDF</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          </>
        )}
      </Card>

      {list.length > 0 && <ExamInsights examId={e.id} refreshKey={refreshKey} />}

      <Card className="mt-6">
        <CardHeader title="Questions" />
        <ol className="space-y-4">
          {(e.questions ?? []).map((q) => (
            <li key={q.id}>
              <p className="font-medium text-ink"><span className="mr-2 font-mono text-brand">{q.label}</span>{q.question} <span className="text-xs text-muted">({q.max_marks} marks)</span></p>
              <p className="mt-1 line-clamp-3 text-sm text-muted">{q.model_answer}</p>
            </li>
          ))}
        </ol>
      </Card>

      <Modal open={confirmDelete} onClose={() => setConfirmDelete(false)} title="Delete this exam?"
        footer={<><Button variant="secondary" onClick={() => setConfirmDelete(false)}>Cancel</Button><Button variant="danger" onClick={remove} icon={<Trash2 className="size-4" />}>Delete permanently</Button></>}>
        <p className="text-sm text-muted">This permanently deletes the exam, all {list.length} answer sheets and their grades. It cannot be undone.</p>
      </Modal>
    </>
  );
}
