import { Suspense } from "react";
import AssignmentView from "./AssignmentView";

async function AssignmentContent({ params }: { params: Promise<{ defectId: string }> }) {
  const { defectId } = await params;
  return <AssignmentView key={defectId} defectId={defectId} />;
}

export default function Page({ params }: { params: Promise<{ defectId: string }> }) {
  return (
    <Suspense fallback={<p className="p-6 text-sm text-slate-500">Loading defect…</p>}>
      <AssignmentContent params={params} />
    </Suspense>
  );
}
