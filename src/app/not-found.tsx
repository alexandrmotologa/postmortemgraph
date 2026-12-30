import Link from "next/link";
import { ArrowLeft } from "@phosphor-icons/react/dist/ssr";

export default function NotFound() {
  return (
    <div className="max-w-xl mx-auto px-4 py-20 text-center">
      <div className="bg-card border border-rule rounded-lg p-8 space-y-4">
        <p className="font-mono text-xs font-semibold text-terracotta">404</p>
        <h1 className="font-serif text-2xl sm:text-3xl font-semibold text-ink">
          Report page not found
        </h1>
        <p className="text-sm text-stone">
          The requested postmortem route does not exist or the report was removed from this workspace.
        </p>
        <div className="pt-2">
          <Link href="/" className="ui-btn ui-btn-primary text-xs">
            <ArrowLeft size={14} aria-hidden="true" />
            <span>Back to Studio</span>
          </Link>
        </div>
      </div>
    </div>
  );
}
