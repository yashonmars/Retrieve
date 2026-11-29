"use client";

import Image from "next/image";

import { useEffect, useState } from "react";
import { API_URL, getAccessToken } from "../lib/api";

export function ReportPhoto({ reportId, itemName }: { reportId: number; itemName: string }) {
  const [photoUrl, setPhotoUrl] = useState("");
  const [message, setMessage] = useState("Loading report photo...");

  useEffect(() => {
    const controller = new AbortController();
    const token = getAccessToken();
    let active = true;
    let objectUrl = "";

    if (!token) {
      // The photo state reflects the current authentication state.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setMessage("Sign in to view this report photo.");
      return () => controller.abort();
    }

    fetch(`${API_URL}/api/reports/${reportId}/image`, {
      headers: { Authorization: `Bearer ${token}` },
      signal: controller.signal,
      cache: "no-store",
    })
      .then((response) => {
        if (!response.ok) throw new Error("The photo could not be loaded.");
        return response.blob();
      })
      .then((image) => {
        objectUrl = URL.createObjectURL(image);
        if (active) {
          setPhotoUrl(objectUrl);
          setMessage("");
        } else {
          URL.revokeObjectURL(objectUrl);
        }
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setMessage(error instanceof Error ? error.message : "The photo could not be loaded.");
      });

    return () => {
      active = false;
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [reportId]);

  return photoUrl
    ? <Image unoptimized width={480} height={400} style={{ width: "auto", height: "auto" }} src={photoUrl} alt={`Photo of ${itemName}`} className="report-photo" />
    : <span className="muted-copy" role="status">{message}</span>;
}
