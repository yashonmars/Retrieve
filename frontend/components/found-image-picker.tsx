"use client";

import Image from "next/image";

import { ChangeEvent, useEffect, useRef, useState } from "react";

const MAX_IMAGE_BYTES = 4 * 1024 * 1024;
const ALLOWED_TYPES = ["image/jpeg", "image/png", "image/webp"];

export function FoundImagePicker({ onImageChange }: { onImageChange: (image: File | null) => void }) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const previewUrlRef = useRef<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [cameraOpen, setCameraOpen] = useState(false);
  const [error, setError] = useState("");

  function stopCamera() {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    setCameraOpen(false);
  }

  function selectImage(image: File | null) {
    if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
    previewUrlRef.current = image ? URL.createObjectURL(image) : null;
    setPreviewUrl(previewUrlRef.current ?? "");
    onImageChange(image);
  }

  async function openCamera() {
    setError("");
    if (!navigator.mediaDevices?.getUserMedia) {
      setError("Camera access is unavailable. Use a secure browser page or upload a photo instead.");
      return;
    }
    stopCamera();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: false });
      streamRef.current = stream;
      setCameraOpen(true);
    } catch (cameraError) {
      const errorName = cameraError instanceof DOMException ? cameraError.name : "";
      setError(errorName === "NotAllowedError" || errorName === "PermissionDeniedError"
        ? "Camera permission was denied. Allow camera access in your browser settings, or upload a photo instead."
        : "The camera could not be opened. Check that a camera is available, or upload a photo instead.");
      stopCamera();
    }
  }

  function capturePhoto() {
    const video = videoRef.current;
    if (!video || !video.videoWidth || !video.videoHeight) {
      setError("Wait for the camera preview to become ready, then try again.");
      return;
    }
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext("2d");
    if (!context) {
      setError("This browser could not capture the camera image. Please upload a photo instead.");
      return;
    }
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob((blob) => {
      if (!blob) {
        setError("The photo could not be captured. Please try again.");
        return;
      }
      const photo = new File([blob], `retrieve-found-${Date.now()}.jpg`, { type: "image/jpeg" });
      selectImage(photo);
      setError("");
      stopCamera();
    }, "image/jpeg", 0.9);
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const image = event.currentTarget.files?.[0] ?? null;
    if (!image) return;
    if (!ALLOWED_TYPES.includes(image.type)) {
      setError("Choose a JPEG, PNG, or WebP image.");
      event.currentTarget.value = "";
      return;
    }
    if (image.size > MAX_IMAGE_BYTES) {
      setError("Choose an image no larger than 4 MB.");
      event.currentTarget.value = "";
      return;
    }
    setError("");
    stopCamera();
    selectImage(image);
    event.currentTarget.value = "";
  }

  function removeImage() {
    stopCamera();
    selectImage(null);
    if (fileInputRef.current) fileInputRef.current.value = "";
    setError("");
  }

  useEffect(() => () => {
    streamRef.current?.getTracks().forEach((track) => track.stop());
    if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current);
  }, []);

  useEffect(() => {
    const video = videoRef.current;
    const stream = streamRef.current;
    if (!cameraOpen || !video || !stream) return;
    video.srcObject = stream;
    void video.play().catch(() => setError("The camera preview could not start. Please try again or upload a photo."));
  }, [cameraOpen]);

  return (
    <section className="image-picker" aria-label="Found item photo">
      <p className="image-picker-heading">Found item photo <span className="label-hint">(optional)</span></p>
      <p className="image-picker-help">Capture a clear photo or choose one from your device. JPEG, PNG, or WebP, up to 4 MB.</p>
      <div className="image-picker-actions">
        <button className="secondary-button" type="button" onClick={() => void openCamera()}>{previewUrl ? "Retake photo" : "Open camera"}</button>
        <label className="secondary-button upload-image-button">Upload from device<input ref={fileInputRef} type="file" accept="image/jpeg,image/png,image/webp" onChange={handleFileChange} /></label>
        {cameraOpen && <button className="secondary-button" type="button" onClick={stopCamera}>Close camera</button>}
      </div>
      {cameraOpen && <div className="camera-preview-wrap"><video ref={videoRef} autoPlay muted playsInline className="camera-preview" /><button className="primary-button" type="button" onClick={capturePhoto}>Capture photo</button></div>}
      {previewUrl && <div className="image-preview-wrap"><Image unoptimized width={440} height={400} style={{ height: "auto" }} src={previewUrl} alt="Preview of the found item" className="image-preview" /><button className="secondary-button" type="button" onClick={removeImage}>Remove image</button></div>}
      {error && <p className="form-error" role="alert">{error}</p>}
      <p className="ai-note">After choosing a photo, you can request AI suggestions before submitting. Manual entry and report submission also work without AI.</p>
    </section>
  );
}
