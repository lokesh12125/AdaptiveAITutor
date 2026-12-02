import { PublicShell } from "../../components/layout/AppShell";
import { LinkButton } from "../../components/ui/primitives";
import { useDocumentTitle } from "../../lib/hooks";

export default function NotFound() {
  useDocumentTitle("Page not found");
  return (
    <PublicShell>
      <div className="mx-auto max-w-md px-4 py-24 text-center">
        <p className="font-mono text-sm text-brand">404</p>
        <h1 className="mt-2 text-3xl font-bold text-ink">Page not found</h1>
        <p className="mt-2 text-muted">The page you were looking for does not exist or has moved.</p>
        <LinkButton to="/" className="mt-6">Back to home</LinkButton>
      </div>
    </PublicShell>
  );
}
