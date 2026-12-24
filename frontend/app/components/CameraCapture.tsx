"use client";

import React, { useRef, useEffect, useState } from "react";

export interface FaceData {
  box: [number, number, number, number];
  match: { user_id: string; name: string } | null;
  confidence?: number;
}

interface CameraCaptureProps {
  onCapture: (dataUrl: string) => void;
  captureIntervalMs?: number | null;
  singleShot?: boolean;
  isLiveMode?: boolean;
  manualCapture?: boolean;
  captureDisabled?: boolean;
  captureButtonLabel?: string;
  facesData?: FaceData[];
  showFaceGuide?: boolean;
  faceGuideLabel?: string;
  captureButtonHidden?: boolean;
  recognitionInProgress?: boolean;
}

const CameraCapture: React.FC<CameraCaptureProps> = ({
  onCapture,
  captureIntervalMs = null,
  singleShot = false,
  isLiveMode = false,
  manualCapture = false,
  captureDisabled = false,
  captureButtonLabel = "Capture",
  facesData = [],
  showFaceGuide = false,
  faceGuideLabel = "Position one face inside the guide",
  captureButtonHidden = false,
  recognitionInProgress = false,
}) => {
  const videoRef = useRef<HTMLVideoElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const intervalRef = useRef<NodeJS.Timeout | null>(null);
  const [cameraStatus, setCameraStatus] = useState<"loading" | "active" | "stopped">("stopped");
  const [cameraError, setCameraError] = useState<string>("");
  const [capturePreview, setCapturePreview] = useState<string>("");
  const processingRef = useRef(false);

  const startCamera = async () => {
    try {
      setCameraStatus("loading");
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: "user" },
      });
      if (videoRef.current) videoRef.current.srcObject = stream;
      setCameraStatus("active");
    } catch (err) {
      console.error("Camera error:", err);
      setCameraError("Failed to access camera.");
      setCameraStatus("stopped");
    }
  };

  const stopCamera = () => {
    const stream = videoRef.current?.srcObject as MediaStream;
    stream?.getTracks().forEach((track) => track.stop());
    if (videoRef.current) videoRef.current.srcObject = null;
    if (intervalRef.current) clearInterval(intervalRef.current);
    setCameraStatus("stopped");
  };

  const capture = () => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas || cameraStatus !== "active") return;

    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

    if (!manualCapture) {
      facesData.forEach((face) => {
        const [x, y, w, h] = face.box;
        ctx.strokeStyle = face.match ? "lime" : "red";
        ctx.lineWidth = 2;
        ctx.strokeRect(x, y, w, h);

        if (face.match) {
          ctx.fillStyle = "lime";
          ctx.font = "16px Arial";
          ctx.fillText(`${face.match.name} (${face.match.user_id})`, x, y - 5);
        } else {
          ctx.fillStyle = "red";
          ctx.font = "16px Arial";
          ctx.fillText("Unknown", x, y - 5);
        }
      });
    }

    const dataUrl = canvas.toDataURL("image/jpeg", 0.8);
    processingRef.current = true;
    setCapturePreview(dataUrl);
    onCapture(dataUrl);
  };

  useEffect(() => {
    if (recognitionInProgress) {
      processingRef.current = true;
      return;
    }
    if (processingRef.current) {
      processingRef.current = false;
      setCapturePreview("");
    }
  }, [recognitionInProgress]);

  useEffect(() => {
    if (singleShot || isLiveMode) startCamera();
    return () => stopCamera();
  }, [singleShot, isLiveMode]);

  useEffect(() => {
    if (intervalRef.current) clearInterval(intervalRef.current);
    if (!manualCapture && captureIntervalMs && isLiveMode && cameraStatus === "active") {
      intervalRef.current = setInterval(capture, captureIntervalMs);
    }
    return () => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
      }
    };
  }, [captureIntervalMs, isLiveMode, manualCapture, cameraStatus, facesData]);

  return (
    <div className="relative w-full max-w-md">
      <video
        ref={videoRef}
        autoPlay
        muted
        playsInline
        className={`rounded-lg shadow-md w-full ${cameraStatus === "active" && !capturePreview ? "block" : "hidden"}`}
        style={{ maxHeight: "360px" }}
      />
      {capturePreview && (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={capturePreview}
          alt="Frozen preview of the captured face"
          className="w-full rounded-lg shadow-md"
          style={{ maxHeight: "360px", objectFit: "contain" }}
        />
      )}
      <canvas ref={canvasRef} className="hidden" />
      {showFaceGuide && cameraStatus === "active" && !capturePreview && (
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
          <div className="h-[72%] w-[58%] rounded-[50%] border-4 border-emerald-400/90 shadow-[0_0_0_9999px_rgba(15,23,42,0.12)]" />
          <span className="absolute top-3 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-full bg-slate-950/80 px-3 py-1.5 text-xs font-semibold text-white">
            {faceGuideLabel}
          </span>
        </div>
      )}
      {cameraStatus === "stopped" && !cameraError && (
        <button
          onClick={startCamera}
          className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 bg-blue-600 text-white px-4 py-2 rounded"
        >
          Start Camera
        </button>
      )}
      {cameraError && (
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 text-red-600">
          {cameraError}
        </div>
      )}
      {manualCapture && cameraStatus === "active" && !captureButtonHidden && (
        <button
          type="button"
          onClick={capture}
          disabled={captureDisabled}
          className="mt-4 w-full rounded-lg bg-emerald-700 px-5 py-3 font-semibold text-white hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50"
        >
          {captureButtonLabel}
        </button>
      )}
    </div>
  );
};

export default CameraCapture;
