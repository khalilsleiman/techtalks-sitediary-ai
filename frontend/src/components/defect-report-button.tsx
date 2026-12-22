"use client";

import { useState } from "react";
import { apiDownload } from "../lib/api";

type Props = {
  defectId: string;
  reference: string;
};

export default function DefectReportButton({ defectId, reference }: Props) {
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState("");

  async function download() {
    if (downloading) return;
    setDownloading(true);
    setError("");

    try {
      const pdf = await apiDownload(
        `/defects/${encodeURIComponent(defectId)}/report.pdf`,
      );

      // Save the file through a temporary link, then free the memory.
      const url = URL.createObjectURL(pdf);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${reference}.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(url), 0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to download the report.");
    } finally {
      setDownloading(false);
    }
  }

  return (
    <div className="mt-2">
      <button
        type="button"
        onClick={download}
        disabled={downloading}
        aria-busy={downloading}
        className="text-sm font-semibold underline disabled:opacity-50"
      >
        {downloading ? "Preparing PDF..." : "Download PDF report"}
      </button>
      {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </div>
  );
}
