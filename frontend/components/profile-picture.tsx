"use client";

import Image from "next/image";
import { ChangeEvent, useEffect, useRef, useState } from "react";
import { API_URL, apiRequest, getAccessToken } from "../lib/api";

const UPDATE_EVENT = "retrieve-profile-picture-updated";
const MAX_PICTURE_BYTES = 2 * 1024 * 1024;
const ACCEPTED_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);

type PictureResult = { profile_picture_url: string | null };
type PictureUpdate = { userId: number; url: string | null };

export function ProfilePicture({
  userId,
  name,
  pictureUrl,
  showLabel = false,
}: {
  userId: number;
  name: string;
  pictureUrl: string | null;
  showLabel?: boolean;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [hasPicture, setHasPicture] = useState(Boolean(pictureUrl));
  const [revision, setRevision] = useState(0);
  const [imageSource, setImageSource] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => setHasPicture(Boolean(pictureUrl)), [pictureUrl]);

  useEffect(() => {
    function handlePictureUpdate(event: Event) {
      const detail = (event as CustomEvent<PictureUpdate>).detail;
      if (detail?.userId !== userId) return;
      setHasPicture(Boolean(detail.url));
      setRevision((current) => current + 1);
    }
    window.addEventListener(UPDATE_EVENT, handlePictureUpdate);
    return () => window.removeEventListener(UPDATE_EVENT, handlePictureUpdate);
  }, [userId]);

  useEffect(() => {
    setImageSource(null);
    if (!hasPicture) return;

    let active = true;
    let objectUrl: string | null = null;
    const token = getAccessToken();
    if (!token) return;

    fetch(`${API_URL}${pictureUrl || "/api/profile/picture"}?v=${revision}`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    })
      .then((response) => {
        if (!response.ok) throw new Error("Could not load profile picture.");
        return response.blob();
      })
      .then((blob) => {
        objectUrl = URL.createObjectURL(blob);
        if (active) setImageSource(objectUrl);
        else URL.revokeObjectURL(objectUrl);
      })
      .catch(() => {
        if (active) setHasPicture(false);
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [hasPicture, pictureUrl, revision]);

  async function uploadPicture(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!ACCEPTED_TYPES.has(file.type)) {
      setMessage("Choose a JPEG, PNG, or WebP image.");
      return;
    }
    if (file.size > MAX_PICTURE_BYTES) {
      setMessage("Profile pictures must be 2 MB or smaller.");
      return;
    }

    setBusy(true);
    setMessage("");
    try {
      const form = new FormData();
      form.append("image", file);
      const result = await apiRequest<PictureResult>("/api/profile/picture", { method: "POST", body: form });
      updatePicture(result.profile_picture_url);
      setMessage("Profile picture updated.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not update profile picture.");
    } finally {
      setBusy(false);
    }
  }

  async function removePicture() {
    setBusy(true);
    setMessage("");
    try {
      const result = await apiRequest<PictureResult>("/api/profile/picture", { method: "DELETE" });
      updatePicture(result.profile_picture_url);
      setMessage("Profile picture removed.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not remove profile picture.");
    } finally {
      setBusy(false);
    }
  }

  function updatePicture(url: string | null) {
    setHasPicture(Boolean(url));
    setRevision((current) => current + 1);
    window.dispatchEvent(new CustomEvent<PictureUpdate>(UPDATE_EVENT, { detail: { userId, url } }));
  }

  const initials = name.trim().split(/\s+/).slice(0, 2).map((part) => part[0]).join("").toUpperCase() || "?";

  return (
    <div className={`profile-picture-control ${showLabel ? "profile-picture-control-large" : ""}`}>
      <button
        className="profile-picture-trigger"
        type="button"
        onClick={() => inputRef.current?.click()}
        disabled={busy}
        aria-label={hasPicture ? "Change profile picture" : "Add profile picture"}
        title={busy ? "Saving profile picture" : "Change profile picture"}
      >
        {imageSource ? <Image src={imageSource} alt={`${name}'s profile picture`} width={42} height={42} unoptimized /> : <span aria-hidden="true">{initials}</span>}
      </button>
      <input ref={inputRef} className="profile-picture-file-input" type="file" accept="image/jpeg,image/png,image/webp" onChange={(event) => void uploadPicture(event)} />
      {showLabel && <div className="profile-picture-details">
        <strong>Profile picture</strong>
        <p>Use a JPEG, PNG, or WebP image up to 2 MB.</p>
        <div className="profile-picture-actions">
          <button className="secondary-button small-button" type="button" onClick={() => inputRef.current?.click()} disabled={busy}>{busy ? "Saving..." : hasPicture ? "Change photo" : "Upload photo"}</button>
          {hasPicture && <button className="text-button" type="button" onClick={() => void removePicture()} disabled={busy}>Remove</button>}
        </div>
        {message && <p className="profile-picture-message" role="status">{message}</p>}
      </div>}
    </div>
  );
}
