import { BookText, FileText, Loader2, Search, Trash2, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { Field, Input } from "../../components/ui/form";
import { Modal, useToast } from "../../components/ui/overlay";
import { Alert, Button, Card, CardHeader, EmptyState, ErrorState, PageHeader, PageSkeleton } from "../../components/ui/primitives";
import { api } from "../../lib/api";
import { cx, plural } from "../../lib/format";
import { useApi, useDocumentTitle } from "../../lib/hooks";

interface Collections { default: string; collections: { name: string; documents: number; total_chunks: number }[] }
interface CollectionStatus { collection: string; total_chunks: number; documents: { document_id: string; source: string; chunk_count: number }[] }
interface Passage { rank: number; score: number; source: string; text: string }

const ACCEPT = ".pdf,.txt,.md,.png,.jpg,.jpeg,.webp,.tif,.tiff,.bmp";

/** Teacher notes and textbook chapters the grader may consult (retrieval-augmented grading). */
export default function ReferenceDocuments() {
  useDocumentTitle("Reference documents");
  const toast = useToast();
  const collections = useApi<Collections>("/rag/collections");
  const [selected, setSelected] = useState<string | null>(null);
  const active = selected ?? collections.data?.default ?? "default";
  const status = useApi<CollectionStatus>(collections.data ? `/rag/status?collection=${encodeURIComponent(active)}` : null);
  const [uploading, setUploading] = useState(false);
  const [newName, setNewName] = useState("");
  const [creating, setCreating] = useState(false);
  const [removing, setRemoving] = useState<{ id: string; source: string } | null>(null);
  const [query, setQuery] = useState("");
  const [passages, setPassages] = useState<Passage[] | null>(null);
  const [searching, setSearching] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  function refresh() {
    collections.reload();
    status.reload();
  }

  async function upload(files: FileList) {
    setUploading(true);
    let added = 0;
    for (const file of Array.from(files)) {
      const form = new FormData();
      form.append("file", file);
      try {
        const result = await api.upload<{ duplicate?: boolean; chunks_added?: number }>(
          `/teacher-documents/upload?collection=${encodeURIComponent(active)}`, form);
        if (result.duplicate) toast(`${file.name} is already in this collection.`, "info");
        else added += 1;
      } catch (err) {
        toast(`${file.name}: ${(err as Error).message}`, "bad");
      }
    }
    if (added) toast(`Indexed ${added} document${added === 1 ? "" : "s"}.`);
    setUploading(false);
    if (fileRef.current) fileRef.current.value = "";
    refresh();
  }

  async function remove() {
    if (!removing) return;
    try {
      await api.del(`/teacher-documents/${removing.id}?collection=${encodeURIComponent(active)}`);
      toast(`Removed ${removing.source}.`);
      refresh();
    } catch (err) {
      toast((err as Error).message, "bad");
    } finally {
      setRemoving(null);
    }
  }

  async function preview() {
    setSearching(true);
    try {
      const result = await api.post<{ results: Passage[] }>("/rag/retrieve", { query, top_k: 4, collection: active });
      setPassages(result.results);
    } catch (err) {
      toast((err as Error).message, "bad");
    } finally {
      setSearching(false);
    }
  }

  if (collections.loading) return <PageSkeleton />;
  if (collections.error) return <ErrorState message={collections.error} onRetry={collections.reload} />;
  const names = collections.data?.collections ?? [];
  const docs = status.data?.documents ?? [];
  const validName = /^[a-z0-9_-]{1,64}$/.test(newName.trim().toLowerCase().replace(/ /g, "-"));

  return (
    <>
      <PageHeader icon={<BookText />} title="Reference documents" subtitle="Notes and textbook chapters the grader can consult, so answers are checked against your course material."
        actions={<Button variant="secondary" onClick={() => setCreating(true)}>New collection</Button>} />

      <Alert tone="info" className="mb-6">
        Documents in the <b>{collections.data?.default}</b> collection are used when grading every question-bank answer.
        Exams can use their own collection. Only passages relevant to the question and model answer are given to the grader — never chosen by the student's answer.
      </Alert>

      <div className="grid grid-cols-1 gap-6 @5xl:grid-cols-3">
        <Card className="@5xl:col-span-1" padded={false}>
          <div className="p-5 pb-3"><CardHeader title="Collections" /></div>
          <ul className="px-2 pb-3">
            {names.map((c) => (
              <li key={c.name}>
                <button onClick={() => { setSelected(c.name); setPassages(null); }}
                  className={cx("flex w-full items-center justify-between rounded-xl px-3 py-2.5 text-left text-sm transition",
                    c.name === active ? "bg-brand-soft text-brand" : "text-ink hover:bg-surface-2")}>
                  <span className="flex min-w-0 items-center gap-2 font-medium"><BookText className="size-4 shrink-0" /><span className="truncate">{c.name}</span></span>
                  <span className="shrink-0 whitespace-nowrap text-xs text-muted">{plural(c.documents, "doc")}</span>
                </button>
              </li>
            ))}
          </ul>
        </Card>

        <div className="space-y-6 @5xl:col-span-2">
          <Card>
            <CardHeader title={`Documents in “${active}”`} subtitle={status.data ? `${plural(status.data.total_chunks, "indexed passage")}` : undefined} />
            <input ref={fileRef} id="doc-upload" type="file" multiple accept={ACCEPT} className="sr-only"
              onChange={(e) => e.target.files?.length && upload(e.target.files)} />
            <label htmlFor="doc-upload" className={cx("mb-5 flex cursor-pointer flex-col items-center gap-2 rounded-2xl border-2 border-dashed border-line px-6 py-8 text-center transition hover:border-brand/60 hover:bg-brand-soft/40",
              uploading && "pointer-events-none opacity-60")}>
              {uploading ? <Loader2 className="size-6 animate-spin text-brand" /> : <Upload className="size-6 text-brand" />}
              <span className="font-semibold text-ink">{uploading ? "Indexing…" : "Upload PDFs, text or images"}</span>
              <span className="text-xs text-muted">Typed PDFs are read directly; scans and photos go through OCR.</span>
            </label>
            {status.loading ? <p className="text-sm text-muted">Loading…</p> : docs.length === 0 ? (
              <EmptyState icon={<FileText className="size-5" />} title="No documents yet">Upload course notes to ground the grader in what you taught.</EmptyState>
            ) : (
              <ul className="divide-y divide-line">
                {docs.map((d) => (
                  <li key={d.document_id} className="flex items-center gap-3 py-3">
                    <FileText className="size-4 shrink-0 text-muted" />
                    <span className="min-w-0 flex-1 truncate text-sm font-medium text-ink">{d.source}</span>
                    <span className="text-xs text-muted">{plural(d.chunk_count, "passage")}</span>
                    <button onClick={() => setRemoving({ id: d.document_id, source: d.source })} className="rounded-lg p-1.5 text-muted hover:bg-bad-soft hover:text-bad" aria-label={`Remove ${d.source}`}>
                      <Trash2 className="size-4" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card>
            <CardHeader title="Test retrieval" subtitle="See which passages the grader would receive for a question." />
            <form onSubmit={(e) => { e.preventDefault(); if (query.trim().length >= 2) preview(); }} className="flex flex-col gap-2 @xl:flex-row">
              <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="e.g. What is a deadlock?" aria-label="Test question" />
              <Button type="submit" loading={searching} disabled={query.trim().length < 2 || !docs.length} icon={<Search className="size-4" />}>Search</Button>
            </form>
            {passages && (
              passages.length === 0 ? <p className="mt-4 text-sm text-muted">No relevant passages found.</p> : (
                <ol className="mt-4 space-y-3">
                  {passages.map((p) => (
                    <li key={p.rank} className="rounded-xl bg-surface-2 p-3 text-sm">
                      <p className="mb-1 flex justify-between text-xs text-muted"><span>{p.source}</span><span>relevance {p.score.toFixed(2)}</span></p>
                      <p className="line-clamp-4 text-ink/90">{p.text}</p>
                    </li>
                  ))}
                </ol>
              )
            )}
          </Card>
        </div>
      </div>

      <Modal open={creating} onClose={() => setCreating(false)} title="New collection"
        footer={<><Button variant="secondary" onClick={() => setCreating(false)}>Cancel</Button>
          <Button disabled={!validName} onClick={() => { setSelected(newName.trim().toLowerCase().replace(/ /g, "-")); setNewName(""); setCreating(false); setPassages(null); }}>Create</Button></>}>
        <Field label="Name" htmlFor="col-name" hint="Letters, digits, - or _ (e.g. os-unit-2). It appears once you upload a document."
          error={newName && !validName ? "Use 1–64 letters, digits, - or _." : null}>
          <Input id="col-name" value={newName} onChange={(e) => setNewName(e.target.value)} autoFocus />
        </Field>
      </Modal>

      <Modal open={!!removing} onClose={() => setRemoving(null)} title="Remove document?"
        footer={<><Button variant="secondary" onClick={() => setRemoving(null)}>Cancel</Button><Button variant="danger" onClick={remove} icon={<Trash2 className="size-4" />}>Remove</Button></>}>
        <p className="text-sm text-muted">“{removing?.source}” will no longer be used for grading. Grades already given are not changed. You can upload it again later.</p>
      </Modal>
    </>
  );
}
