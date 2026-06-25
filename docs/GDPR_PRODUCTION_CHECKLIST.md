# GDPR Production Checklist (SECD)

## Required Legal/Process Artifacts
- Data Processing Agreement (DPA) with each institution/client.
- Records of Processing Activities (RoPA) for candidate data, audio, video, logs.
- Data Protection Impact Assessment (DPIA) for proctoring and biometrics.
- Lawful basis statement and consent flow text for exam candidates.
- Subprocessor register and transfer mechanism documentation.

## Technical Controls
- Encryption at rest for IDs, snapshots, evidence, and backups.
- Encryption in transit (TLS) for frontend, API, Socket.IO, and LMS calls.
- Role-based access for `admin`, `auditor`, `moderator`, `candidate`.
- Session timeout and token expiry enforced for admin/candidate sessions.
- Tamper checks and immutable audit log retention policy.

## Data Lifecycle
- Defined retention windows for telemetry, incidents, media, and appeals.
- Automated deletion jobs after retention expiry.
- Data export and erasure workflow for DSAR requests.
- Incident response workflow with breach notification SLAs.

## Operational Evidence
- Access review logs (monthly/quarterly).
- Backup restore test reports.
- Security patch cadence records.
- Pen-test and vulnerability scan reports.

## Status Note
Code support exists for many controls, but legal sign-off and operational records must be completed by the deployment owner.
