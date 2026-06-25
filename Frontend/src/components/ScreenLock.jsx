import { useEffect } from "react";

export default function ScreenLock({ examId = 1, onSignal }) {
  useEffect(() => {
    let fullscreenCount = 0;
    let clipboardCount = 0;

    const enableFullscreen = async () => {
      if (!document.fullscreenElement) {
        try {
          await document.documentElement.requestFullscreen();
        } catch {}
      }
    };

    enableFullscreen();

    const handleFullscreenExit = async () => {
      if (!document.fullscreenElement) {
        fullscreenCount += 1;
        await onSignal?.("FULLSCREEN_EXIT", { count: fullscreenCount, exam_id: examId });
        alert("Fullscreen exit detected!");
      }
    };

    const handleClipboardEvent = async (event) => {
      event.preventDefault();
      clipboardCount += 1;
      await onSignal?.("COPY_PASTE", { count: clipboardCount, exam_id: examId });
    };

    const handleContextMenu = (event) => {
      event.preventDefault();
    };

    const handleKeyDown = async (event) => {
      if ((event.ctrlKey || event.metaKey) && ["c", "v", "x", "a", "p", "s"].includes(event.key.toLowerCase())) {
        event.preventDefault();
        clipboardCount += 1;
        await onSignal?.("COPY_PASTE", { count: clipboardCount, shortcut: event.key.toLowerCase(), exam_id: examId });
      }
    };

    document.addEventListener("fullscreenchange", handleFullscreenExit);
    document.addEventListener("copy", handleClipboardEvent);
    document.addEventListener("cut", handleClipboardEvent);
    document.addEventListener("paste", handleClipboardEvent);
    document.addEventListener("contextmenu", handleContextMenu);
    document.addEventListener("keydown", handleKeyDown);

    return () => {
      document.removeEventListener("fullscreenchange", handleFullscreenExit);
      document.removeEventListener("copy", handleClipboardEvent);
      document.removeEventListener("cut", handleClipboardEvent);
      document.removeEventListener("paste", handleClipboardEvent);
      document.removeEventListener("contextmenu", handleContextMenu);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [examId, onSignal]);

  return null;
}

