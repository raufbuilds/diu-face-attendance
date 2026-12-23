"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:5000";

interface Subject {
  _id: string;
  subjectName: string;
  active: boolean;
}

interface AttendanceSession {
  sessionId: string;
  subjectId: string;
  subjectName: string;
  startedAt: string;
  endedAt: string | null;
  status: "active" | "finalized";
}

interface AttendanceRecord {
  studentId: string;
  studentName: string;
  section: string;
  academicSession: string;
  attendanceDate: string;
  attendanceTime: string;
  attendanceStatus: "Present" | "Absent";
  sessionId: string;
  subjectId: string;
  subjectName: string;
  sessionStatus: AttendanceSession["status"];
}

export default function AttendanceRecordsPage() {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [subjectId, setSubjectId] = useState("");
  const [records, setRecords] = useState<AttendanceRecord[]>([]);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState("");

  const loadSubjects = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE}/api/management/subjects`, {
        credentials: "include",
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Unable to load subjects");
      const availableSubjects: Subject[] = result.subjects;
      setSubjects(availableSubjects);
      setSubjectId((current) => current || availableSubjects[0]?._id || "");
      setMessage("");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Unable to load subjects");
      setLoading(false);
    }
  }, []);

  const loadAttendance = useCallback(async (selectedSubjectId: string) => {
    if (!selectedSubjectId) {
      setRecords([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const response = await fetch(
        `${API_BASE}/api/management/subjects/${encodeURIComponent(selectedSubjectId)}/attendance-sessions`,
        { credentials: "include" },
      );
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Unable to load attendance sessions");
      const sessions: AttendanceSession[] = result.sessions;
      const sessionRecords = await Promise.all(sessions.map(async (attendanceSession) => {
        const detailResponse = await fetch(
          `${API_BASE}/api/management/attendance-sessions/${encodeURIComponent(attendanceSession.sessionId)}`,
          { credentials: "include" },
        );
        const detail = await detailResponse.json();
        if (!detailResponse.ok) throw new Error(detail.error || "Unable to load session records");
        return (detail.records as Omit<AttendanceRecord, "subjectName" | "sessionStatus">[]).map((record) => ({
          ...record,
          subjectName: attendanceSession.subjectName,
          sessionStatus: attendanceSession.status,
        }));
      }));
      setRecords(sessionRecords.flat());
      setMessage("");
    } catch (error) {
      setRecords([]);
      setMessage(error instanceof Error ? error.message : "Unable to load attendance records");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSubjects();
  }, [loadSubjects]);

  useEffect(() => {
    void loadAttendance(subjectId);
  }, [loadAttendance, subjectId]);

  const visibleRecords = useMemo(() => {
    const term = search.trim().toLowerCase();
    if (!term) return records;
    return records.filter((record) =>
      record.studentId.toLowerCase().includes(term)
      || record.studentName.toLowerCase().includes(term),
    );
  }, [records, search]);

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-8 text-slate-900 sm:px-8">
      <div className="mx-auto max-w-7xl">
        <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
          <div>
            <p className="text-sm font-semibold uppercase tracking-wide text-emerald-800">
              Daffodil International University · DIU
            </p>
            <h1 className="mt-1 text-3xl font-bold">Attendance Records</h1>
            <p className="mt-2 text-slate-600">Review saved records by subject and attendance session.</p>
          </div>
          <Link
            className="rounded-md border border-slate-300 bg-white px-4 py-2 font-medium hover:bg-slate-100"
            href="/teacher/dashboard"
          >
            Teacher dashboard
          </Link>
        </header>

        <section className="mb-6 grid gap-4 rounded-lg border border-slate-200 bg-white p-5 sm:grid-cols-2">
          <label className="text-sm font-semibold">
            Subject
            <select
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 font-normal"
              value={subjectId}
              onChange={(event) => setSubjectId(event.target.value)}
              disabled={subjects.length === 0}
            >
              <option value="">Select a subject</option>
              {subjects.map((subject) => (
                <option key={subject._id} value={subject._id}>{subject.subjectName}</option>
              ))}
            </select>
          </label>
          <label className="text-sm font-semibold">
            Search student
            <input
              className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2 font-normal"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Student ID or name"
            />
          </label>
        </section>

        {message && (
          <p className="mb-4 rounded-md border border-rose-200 bg-rose-50 p-3 text-sm text-rose-900" role="alert">
            {message}
          </p>
        )}

        <section className="overflow-hidden rounded-lg border border-slate-200 bg-white">
          {loading ? (
            <p className="p-8 text-center text-slate-600" role="status">Loading attendance records…</p>
          ) : visibleRecords.length === 0 ? (
            <p className="p-8 text-center text-slate-600">
              {records.length === 0 ? "No attendance records for this subject yet." : "No students match your search."}
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[900px] text-left text-sm">
                <thead className="bg-slate-100 text-xs uppercase tracking-wide text-slate-600">
                  <tr>
                    <th className="p-3">Subject</th>
                    <th className="p-3">Student ID</th>
                    <th className="p-3">Student name</th>
                    <th className="p-3">Section</th>
                    <th className="p-3">Academic session</th>
                    <th className="p-3">Date</th>
                    <th className="p-3">Time</th>
                    <th className="p-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-200">
                  {visibleRecords.map((record, index) => (
                    <tr key={`${record.sessionId}-${record.studentId}-${index}`} className="hover:bg-slate-50">
                      <td className="p-3 font-medium">{record.subjectName}</td>
                      <td className="p-3 font-mono">{record.studentId}</td>
                      <td className="p-3">{record.studentName}</td>
                      <td className="p-3">{record.section}</td>
                      <td className="p-3">{record.academicSession}</td>
                      <td className="p-3">{record.attendanceDate}</td>
                      <td className="p-3">{record.attendanceTime}</td>
                      <td className={`p-3 font-semibold ${record.attendanceStatus === "Present" ? "text-emerald-800" : "text-rose-800"}`}>
                        {record.attendanceStatus}
                        {record.sessionStatus === "active" && <span className="ml-1 text-xs font-normal text-slate-500">(session active)</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
