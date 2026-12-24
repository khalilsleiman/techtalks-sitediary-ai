# SDA-19 | Individual defect reports

Open a defect and choose **Download PDF report**. The engineer receives a ReportLab PDF named after the defect reference. The [sample](samples/SDA-19-sample-report.pdf), [download view](screenshots/sda-19-download.png) and [rendered first page](screenshots/sda-19-preview.png) use synthetic accounts and illustrated test evidence.

## API

`GET /defects/{id}/report.pdf` returns an uncached attachment with media type `application/pdf`. An active project engineer is required. Invalid sessions return 401, assigned contractors receive 403 and callers without visibility receive 404. Authorization precedes storage initialization and private reads. Missing, unreadable or corrupt required evidence returns 503 without exposing object keys. Retry once storage or the evidence is restored.

The report includes the UUID, reference, project, area, description, status, registration, inspection evidence, current or final contractor and due date. Each numbered repair resolves its own assignment, evidence, submitted notes, reviewer, dates and decision. Legacy rejections without a reason display "Not recorded". The history uses the same sequence as the timeline. Times are UTC. Optional absent details use a dash. The standard ReportLab fonts have limited coverage outside Western European scripts.

See [repair and migration contracts](SDA-18.md) and [verification](SDA-20.md). Karim Kanaan authored the report service, endpoint, renderer and download button. Hadi Faraj integrated access checks, repair details, evidence validation and pagination.
