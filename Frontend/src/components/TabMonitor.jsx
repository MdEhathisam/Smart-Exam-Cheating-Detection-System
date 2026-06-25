import { useEffect } from "react";

import { autoSubmitExam, recordViolation } from "../services/api_improved";

export default function TabMonitor({ examId = 1, onAutoSubmit, onViolation }) {
  useEffect(() => {
    const handleVisibilityChange = async () => {
      if (!document.hidden) return;

      const result = await recordViolation(
        examId,
        "TAB_SWITCH",
        "Candidate navigated away from the exam screen."
      );

      if (!result.ok) {
        return;
      }

      const data = result.data;

      onViolation(data.violations);

      if (data.submitted) {
        await autoSubmitExam(examId);
        onAutoSubmit();
      }
    };

    document.addEventListener("visibilitychange", handleVisibilityChange);
    return () =>
      document.removeEventListener("visibilitychange", handleVisibilityChange);
  }, [onAutoSubmit, onViolation]);

  return null;
}
