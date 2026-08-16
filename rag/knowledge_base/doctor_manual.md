# Doctor Manual

## Managing Your Weekly Availability
Set your weekly availability from the Settings tab by adding time ranges for each day of the week.
The booking system automatically breaks each range into 30-minute slots and hides any slot that is
already booked, so patients (and the AI Assistant's booking wizard) always see accurate, real-time
availability.

## Recording a Health Record
When you see a patient, add their vitals (heart rate, blood pressure, troponin, ejection fraction,
cardiac output, SpO2) plus an ECG note, diagnosis and free-text notes from the Patient Records tab.
Every record you save immediately becomes available to that patient in their own portal and to the AI
Assistant when they ask about their health.

## Reading the AI Risk Score
The ML risk-screening score shown next to a patient's latest vitals is produced by a lightweight
model trained on synthetic data for this student project. Treat it strictly as a decision-support
signal to prioritize your attention -- never as a diagnosis.

## Doctor Insight AI
Doctor Insight AI is scoped to your own patients only -- it cannot look up a patient you have not
personally seen. Use it to quickly summarize a patient's trend, ask which of your patients are
currently flagged high risk, or check your schedule over a date range in a single question instead of
asking day-by-day.

## Appointment Statuses
Appointments move through pending -> confirmed -> completed, or to cancelled at any point before
completion. Confirm an appointment once you've reviewed it, and mark it completed after the visit so
it correctly contributes to your analytics and the hospital's performance reporting.
