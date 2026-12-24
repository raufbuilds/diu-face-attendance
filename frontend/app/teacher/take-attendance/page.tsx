"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import CameraCapture from "../../components/CameraCapture";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:5000";

async function readApiResponse(response: Response) {
  const contentType = response.headers.get("content-type")?.toLowerCase() ?? "";
  if (!contentType.includes("json")) {
    const body = await response.text();
    if (body.trimStart().startsWith("<")) {
      throw new Error(
        `The API returned an HTML page (HTTP ${response.status}). Check that NEXT_PUBLIC_API_BASE_URL points to Flask (default: http://localhost:5000), then restart Next.js.`,
      );
    }
    throw new Error(`The API returned a non-JSON response (HTTP ${response.status}).`);
  }
  return response.json();
}

interface Subject {
  _id: string;
  subjectName: string;
  active: boolean;
}

interface Student {
  studentId: string;
  studentName: string;
  section: string;
  academicSession: string;
  faceRegistered: boolean;
}

interface RecognitionResult {
  student: Student | null;
  status: "present" | "duplicate" | "unknown" | "low_confidence" | "recognition_error" | "not_enrolled" | "face_not_ready";
  confidence?: number | null;
  box: [number, number, number, number];
  message: string;
}

interface AttendanceRecord extends Student {
  subjectId: string;
  sessionId: string;
  attendanceDate: string;
  attendanceTime: string;
  attendanceStatus: "Present" | "Absent";
  recognitionConfidence: number | null;
}

interface SessionSummary {
  totalStudents: number;
  present: number;
  absent: number;
}

export default function TakeAttendancePage() {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [students, setStudents] = useState<Student[]>([]);
  const [subjectId, setSubjectId] = useState("");
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [starting, setStarting] = useState(false);
  const [finalizing, setFinalizing] = useState(false);
  const [isRecognizing, setIsRecognizing] = useState(false);
  const [hasScanned, setHasScanned] = useState(false);
  const [loadingSubjects, setLoadingSubjects] = useState(true);
  const [message, setMessage] = useState("");
  const [liveNotice, setLiveNotice] = useState("");
  const [recognized, setRecognized] = useState<RecognitionResult[]>([]);
  const [presentIds, setPresentIds] = useState<Set<string>>(new Set());
  const [summary, setSummary] = useState<SessionSummary | null>(null);
  const [records, setRecords] = useState<AttendanceRecord[]>([]);
  const [subjectName, setSubjectName] = useState("");
  const recognitionRequest = useRef<Promise<void> | null>(null);
  const recognitionLock = useRef(false);

  const loadSubjects = useCallback(async () => {
    setLoadingSubjects(true);
    try {
      const response = await fetch(`${API_BASE}/api/management/subjects`, { credentials: "include" });
      const result = await readApiResponse(response);
      if (!response.ok) throw new Error(result.error || "Unable to load subjects");
      setSubjects(result.subjects.filter((subject: Subject) => subject.active));
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Unable to load subjects");
    } finally {
      setLoadingSubjects(false);
    }
  }, []);

  useEffect(() => {
    void loadSubjects();
  }, [loadSubjects]);

  const loadRoster = async (id: string) => {
    setSubjectId(id);
    setSessionId(null);
    setStudents([]);
    setMessage("");
    setSummary(null);
    setRecords([]);
    setRecognized([]);
    setPresentIds(new Set());
    const subject = subjects.find((item) => item._id === id);
    setSubjectName(subject?.subjectName ?? "");
    if (!id) return;

    try {
      const response = await fetch(
        `${API_BASE}/api/management/subjects/${encodeURIComponent(id)}/attendance-roster`,
        { credentials: "include" },
      );
      const result = await readApiResponse(response);
      if (!response.ok) throw new Error(result.error || "Unable to load enrolled students");
      setStudents(result.students);
      setSubjectName(result.subject.subjectName);
      if (result.students.length === 0) setMessage("No active students are enrolled in this subject.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Unable to load enrolled students");
    }
  };

  const startSession = async () => {
    if (!subjectId) {
      setMessage("Select a subject first.");
      return;
    }
    setStarting(true);
    setMessage("");
    try {
      const response = await fetch(`${API_BASE}/api/management/attendance-sessions`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ subjectId }),
      });
      const result = await readApiResponse(response);
      if (!response.ok) throw new Error(result.error || "Unable to start attendance");
      setSessionId(result.session.sessionId);
      setStudents(result.students);
      setSubjectName(result.session.subjectName);
      setSummary(null);
      setRecords([]);
      setPresentIds(new Set());
      setRecognized([]);
      setHasScanned(false);
      setLiveNotice("");
      setRunning(true);
      setMessage("Attendance is live. Scan one student at a time; results are reviewed before the next scan.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Unable to start attendance");
    } finally {
      setStarting(false);
    }
  };

  const recognizeFrame = useCallback(async (image: string) => {
    if (!sessionId || !running || recognitionLock.current) return;
    recognitionLock.current = true;
    setIsRecognizing(true);
    setHasScanned(true);
    setLiveNotice("Recognizing face…");
    const request = (async () => {
      try {
        const response = await fetch(
          `${API_BASE}/api/management/attendance-sessions/${encodeURIComponent(sessionId)}/recognize`,
          {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ image }),
          },
        );
        const result = await readApiResponse(response);
        if (!response.ok) throw new Error(result.error || "Recognition request failed");
        const recognitionResults: RecognitionResult[] = result.faces ?? [];
        if (recognitionResults.length === 0) {
          setLiveNotice(result.message || "No face detected");
          return;
        }
        setRecognized((previous) => {
          const next = [...recognitionResults, ...previous];
          return next.slice(0, 20);
        });
        const newlyPresent = recognitionResults
          .filter((item) => item.status === "present" && item.student)
          .map((item) => item.student!.studentId);
        if (newlyPresent.length > 0) {
          setPresentIds((previous) => new Set([...previous, ...newlyPresent]));
        }
        const newestNotice = recognitionResults.find((item) =>
          ["unknown", "low_confidence", "not_enrolled", "recognition_error"].includes(item.status),
        );
        setLiveNotice(newestNotice?.message ?? recognitionResults[0]?.message ?? "");
      } catch (error) {
        setLiveNotice(error instanceof Error ? error.message : "Recognition failed");
      }
    })();
    recognitionRequest.current = request;
    try {
      await request;
    } finally {
      recognitionLock.current = false;
      setIsRecognizing(false);
      if (recognitionRequest.current === request) recognitionRequest.current = null;
    }
  }, [running, sessionId]);

  const stopSession = async () => {
    if (!sessionId || finalizing) return;
    setRunning(false);
    setFinalizing(true);
    setMessage("Finalizing attendance and recording absences…");
    try {
      if (recognitionRequest.current) await recognitionRequest.current;
      const response = await fetch(
        `${API_BASE}/api/management/attendance-sessions/${encodeURIComponent(sessionId)}/finalize`,
        { method: "POST", credentials: "include" },
      );
      const result = await readApiResponse(response);
      if (!response.ok) throw new Error(result.error || "Unable to finalize attendance");
      setSummary(result.summary);
      setRecords(result.records);
      setMessage("Attendance session finalized and saved.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Unable to finalize attendance");
      setRunning(false);
    } finally {
      setFinalizing(false);
    }
  };

  const selectedSubject = subjects.find((subject) => subject._id === subjectId);
  const presentCount = presentIds.size;
  const unknownCount = recognized.filter((item) =>
  ["unknown", "low_confidence", "face_not_ready"].includes(item.status),
  ).length;

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-8 text-slate-900 sm:px-8">
      <div className="mx-auto max-w-7xl">
        <header className="mb-8 flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-sm font-semibold uppercase tracking-wide text-emerald-700">
              Daffodil International University · DIU
            </p>
            <h1 className="mt-1 text-3xl font-bold">Take Attendance</h1>
            <p className="mt-2 text-slate-600">Start and finalize a subject-specific class session.</p>
          </div>
          <Link className="rounded-lg border border-slate-300 bg-white px-4 py-2 font-medium hover:bg-slate-100" href="/teacher/dashboard">
            Teacher dashboard
          </Link>
        </header>

        <section className="mb-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="grid gap-4 md:grid-cols-[minmax(0,1fr)_auto] md:items-end">
            <label className="block text-sm font-semibold">
              Subject
              <select
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-3"
                value={subjectId}
                onChange={(event) => void loadRoster(event.target.value)}
                disabled={running || loadingSubjects}
              >
                <option value="">{loadingSubjects ? "Loading subjects…" : "Select a subject"}</option>
                {subjects.map((subject) => (
                  <option key={subject._id} value={subject._id}>{subject.subjectName}</option>
                ))}
              </select>
            </label>
            {running ? (
              <button
                className="rounded-lg bg-rose-700 px-5 py-3 font-semibold text-white hover:bg-rose-800 disabled:opacity-50"
                onClick={() => void stopSession()}
                disabled={finalizing}
              >
                {finalizing ? "Finalizing…" : "Stop & Finalize"}
              </button>
            ) : sessionId && !summary ? (
              <button
                className="rounded-lg bg-amber-700 px-5 py-3 font-semibold text-white hover:bg-amber-800 disabled:opacity-50"
                onClick={() => void stopSession()}
                disabled={finalizing}
              >
                {finalizing ? "Finalizing…" : "Retry Finalization"}
              </button>
            ) : (
              <button
                className="rounded-lg bg-emerald-700 px-5 py-3 font-semibold text-white hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-50"
                onClick={() => void startSession()}
                disabled={!subjectId || students.length === 0 || starting || finalizing}
              >
                {starting ? "Starting…" : "Start Attendance"}
              </button>
            )}
          </div>
          {selectedSubject && <p className="mt-3 text-sm text-slate-600">Selected: {selectedSubject.subjectName}</p>}
          {message && <p className="mt-4 rounded-lg bg-slate-100 p-3 text-sm text-slate-800" role="status">{message}</p>}
        </section>

        {subjectId && !running && students.length > 0 && (
          <section className="mb-6 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-3 text-xl font-semibold">Enrolled students ({students.length})</h2>
            {students.some((student) => !student.faceRegistered) && (
              <p className="mb-3 rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
                Some enrolled students do not have a face profile and cannot be recognized until a teacher registers one.
              </p>
            )}
            <div className="overflow-x-auto">
              <table className="w-full min-w-[560px] text-left text-sm">
                <thead className="border-b bg-slate-50 text-slate-600">
                  <tr><th className="p-3">Student ID</th><th className="p-3">Name</th><th className="p-3">Section</th><th className="p-3">Academic session</th><th className="p-3">Face profile</th></tr>
                </thead>
                <tbody>
                  {students.map((student) => (
                    <tr className="border-b last:border-0" key={student.studentId}>
                      <td className="p-3 font-mono">{student.studentId}</td>
                      <td className="p-3">{student.studentName}</td>
                      <td className="p-3">{student.section}</td>
                      <td className="p-3">{student.academicSession}</td>
                      <td className="p-3">{student.faceRegistered ? "Registered" : "Not registered"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {running && (
          <div className="grid gap-6 xl:grid-cols-[minmax(0,1.3fr)_minmax(360px,0.7fr)]">
            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
                <div>
                  <p className="text-sm font-semibold uppercase tracking-wide text-emerald-700">Live attendance</p>
                  <h2 className="mt-1 text-xl font-bold">{subjectName}</h2>
                </div>
                <div className="flex gap-4">
                  <div className="rounded-lg bg-emerald-50 px-4 py-2 text-center">
                    <div className="text-2xl font-bold text-emerald-800">{presentCount}</div>
                    <div className="text-xs text-emerald-800">Present</div>
                  </div>
                  <div className="rounded-lg bg-rose-50 px-4 py-2 text-center">
                    <div className="text-2xl font-bold text-rose-800">{unknownCount}</div>
                    <div className="text-xs text-rose-800">Unknown / low confidence</div>
                  </div>
                </div>
              </div>
              <CameraCapture
                onCapture={(image) => { void recognizeFrame(image); }}
                captureIntervalMs={null}
                isLiveMode
                manualCapture
                captureDisabled={isRecognizing}
                captureButtonHidden={isRecognizing}
                captureButtonLabel={isRecognizing ? "Recognizing…" : hasScanned ? "Capture next student" : "Capture first student"}
                recognitionInProgress={isRecognizing}
                showFaceGuide
                faceGuideLabel={
                  hasScanned
                    ? "Position the next face inside the circle"
                    : "Position one face inside the circle"
                }
              />
              {liveNotice && (
                <p className={`mt-4 rounded-lg p-3 text-sm ${liveNotice.toLowerCase().includes("unknown") || liveNotice.toLowerCase().includes("confidence") ? "bg-amber-50 text-amber-900" : "bg-emerald-50 text-emerald-900"}`} role="status">
                  {liveNotice}
                </p>
              )}
              <p className="mt-4 text-sm text-slate-500">
                Keep one student in view for each scan. Recognition runs only when you press the button, so you can confirm the result before pressing Next. Only enrolled students above the configured confidence threshold are marked present.
              </p>
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="mb-4 text-xl font-semibold">Recognition activity</h2>
              {recognized.length === 0 ? (
                <p className="py-8 text-center text-slate-500">Waiting for faces…</p>
              ) : (
                <ul className="max-h-[560px] space-y-3 overflow-y-auto">
                  {recognized.map((item, index) => (
                    <li className="rounded-lg border border-slate-200 p-3" key={`${item.status}-${item.student?.studentId ?? "unknown"}-${index}`}>
                      <div className="flex items-start justify-between gap-3">
                        <div>
                          <p className="font-semibold">{item.student?.studentName ?? "Unknown face"}</p>
                          {item.student && (
                            <p className="mt-1 font-mono text-xs text-slate-600">
                              {item.student.studentId} · Section {item.student.section} · {item.student.academicSession}
                            </p>
                          )}
                        </div>
                        <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${item.status === "present" ? "bg-emerald-100 text-emerald-800" : item.status === "duplicate" ? "bg-blue-100 text-blue-800" : "bg-amber-100 text-amber-900"}`}>
                          {item.status.replace("_", " ")}
                        </span>
                      </div>
                      <p className="mt-2 text-sm text-slate-600">{item.message}</p>
                      {item.confidence !== undefined && item.confidence !== null && (
                        <p className="mt-1 text-xs text-slate-500">Recognition score: {item.confidence}%</p>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        )}

        {summary && (
          <section className="mt-6 rounded-xl border border-emerald-200 bg-white p-5 shadow-sm">
            <h2 className="text-xl font-bold">Session summary · {subjectName}</h2>
            <div className="mt-4 grid gap-3 sm:grid-cols-3">
              <div className="rounded-lg bg-slate-50 p-4"><p className="text-sm text-slate-600">Total enrolled</p><p className="mt-1 text-2xl font-bold">{summary.totalStudents}</p></div>
              <div className="rounded-lg bg-emerald-50 p-4"><p className="text-sm text-emerald-800">Present</p><p className="mt-1 text-2xl font-bold text-emerald-800">{summary.present}</p></div>
              <div className="rounded-lg bg-rose-50 p-4"><p className="text-sm text-rose-800">Absent</p><p className="mt-1 text-2xl font-bold text-rose-800">{summary.absent}</p></div>
            </div>
            <div className="mt-5 overflow-x-auto">
              <table className="w-full min-w-[700px] text-left text-sm">
                <thead className="border-b bg-slate-50 text-slate-600">
                  <tr><th className="p-3">Student ID</th><th className="p-3">Name</th><th className="p-3">Section</th><th className="p-3">Academic session</th><th className="p-3">Time</th><th className="p-3">Status</th></tr>
                </thead>
                <tbody>
                  {records.map((record) => (
                    <tr className="border-b last:border-0" key={record.studentId}>
                      <td className="p-3 font-mono">{record.studentId}</td>
                      <td className="p-3">{record.studentName}</td>
                      <td className="p-3">{record.section}</td>
                      <td className="p-3">{record.academicSession}</td>
                      <td className="p-3">{record.attendanceTime}</td>
                      <td className={`p-3 font-semibold ${record.attendanceStatus === "Present" ? "text-emerald-700" : "text-rose-700"}`}>{record.attendanceStatus}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}
      </div>
    </main>
  );
}
