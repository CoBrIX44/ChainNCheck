import { Suspense } from "react";

import { ProjectWorkspace } from "./workspace";

export default function ProjectPage() {
  // The id is read with useParams inside the client tree; Suspense lets the shell prerender.
  return (
    <Suspense fallback={<div className="flex flex-1 items-center justify-center text-sm text-muted">Loading…</div>}>
      <ProjectWorkspace />
    </Suspense>
  );
}
