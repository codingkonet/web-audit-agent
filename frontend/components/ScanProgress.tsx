"use client";
import { useEffect, useRef } from "react";
import { useQueryClient } from "@tanstack/react-query";

interface Props {
  scanId: string;
  onComplete?: () => void;
}

export default function ScanProgress({ scanId, onComplete }: Props) {
  const qc = useQueryClient();
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    const wsUrl = `${process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000"}/ws/scans/${scanId}`;
    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onmessage = (e) => {
      const data = JSON.parse(e.data);
      qc.setQueryData(["scan", scanId], (old: any) =>
        old ? { ...old, ...data } : data
      );
      if (data.status === "completed" || data.status === "failed") {
        qc.invalidateQueries({ queryKey: ["scan", scanId] });
        qc.invalidateQueries({ queryKey: ["issues", scanId] });
        onComplete?.();
        ws.close();
      }
    };

    ws.onerror = () => ws.close();

    return () => ws.close();
  }, [scanId, qc, onComplete]);

  return null;
}
