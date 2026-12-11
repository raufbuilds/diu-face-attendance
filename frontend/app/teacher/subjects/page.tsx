"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import Link from "next/link";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:5000";

interface Student {
  studentId: string;
  studentName: string;
}

interface Subject {
  _id: string;
  subjectName: string;
  active: boolean;
  enrollmentCount: number;
  students?: Student[];
}

interface StudentOption extends Student {
  section: string;
  academicSession: string;
}

export default function SubjectManagementPage() {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [students, setStudents] = useState<StudentOption[]>([]);
  const [subjectName, setSubjectName] = useState("");
  const [active, setActive] = useState(true);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [selectedSubjectId, setSelectedSubjectId] = useState("");
  const [selectedStudentId, setSelectedStudentId] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [subjectResponse, studentResponse] = await Promise.all([
        fetch(`${API_BASE}/api/management/subjects`, { credentials: "include" }),
        fetch(`${API_BASE}/api/management/students`, { credentials: "include" }),
      ]);
      const [subjectResult, studentResult] = await Promise.all([
        subjectResponse.json(),
        studentResponse.json(),
      ]);
      if (!subjectResponse.ok) throw new Error(subjectResult.error || "Unable to load subjects");
      if (!studentResponse.ok) throw new Error(studentResult.error || "Unable to load students");

      const subjectList: Subject[] = await Promise.all(
        subjectResult.subjects.map(async (subject: Subject) => {
          const response = await fetch(
            `${API_BASE}/api/management/subjects/${encodeURIComponent(subject._id)}/enrollments`,
            { credentials: "include" },
          );
          const result = await response.json();
          if (!response.ok) throw new Error(result.error || "Unable to load subject enrollments");
          return { ...subject, students: result.students };
        }),
      );
      setSubjects(subjectList);
      setStudents(studentResult.students);
      setMessage("");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Unable to load management data");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const submitSubject = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setMessage("");
    try {
      const response = await fetch(
        editingId
          ? `${API_BASE}/api/management/subjects/${encodeURIComponent(editingId)}`
          : `${API_BASE}/api/management/subjects`,
        {
          method: editingId ? "PUT" : "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ subjectName, active }),
        },
      );
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Unable to save subject");
      setSubjectName("");
      setActive(true);
      setEditingId(null);
      setMessage(editingId ? "Subject updated." : "Subject added.");
      await loadData();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Unable to save subject");
    } finally {
      setSaving(false);
    }
  };

  const enrollStudent = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setMessage("");
    try {
      const response = await fetch(`${API_BASE}/api/management/enrollments`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ studentId: selectedStudentId, subjectId: selectedSubjectId }),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Unable to enroll student");
      setMessage("Student enrolled.");
      await loadData();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Unable to enroll student");
    }
  };

  const removeEnrollment = async (studentId: string, subjectId: string) => {
    setMessage("");
    try {
      const response = await fetch(
        `${API_BASE}/api/management/enrollments/${encodeURIComponent(studentId)}/${encodeURIComponent(subjectId)}`,
        { method: "DELETE", credentials: "include" },
      );
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Unable to remove enrollment");
      setMessage("Enrollment removed.");
      await loadData();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Unable to remove enrollment");
    }
  };

  return (
    <main className="min-h-screen bg-slate-50 px-4 py-8 text-slate-900 sm:px-8">
      <div className="mx-auto max-w-6xl">
        <header className="mb-8 flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-sm font-semibold uppercase tracking-wide text-emerald-700">
              Daffodil International University · DIU
            </p>
            <h1 className="mt-1 text-3xl font-bold">Subject Management</h1>
            <p className="mt-2 text-slate-600">Manage subjects and student enrollments.</p>
          </div>
          <Link className="rounded-lg border border-slate-300 bg-white px-4 py-2 font-medium hover:bg-slate-100" href="/teacher/dashboard">
            Teacher dashboard
          </Link>
        </header>

        <div className="grid gap-6 lg:grid-cols-[1fr_1.2fr]">
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-4 text-xl font-semibold">{editingId ? "Edit subject" : "Add subject"}</h2>
            <form className="space-y-4" onSubmit={submitSubject}>
              <label className="block text-sm font-medium">
                Subject name
                <input
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  required
                  maxLength={160}
                  value={subjectName}
                  onChange={(event) => setSubjectName(event.target.value)}
                />
              </label>
              <label className="flex items-center gap-2 text-sm font-medium">
                <input type="checkbox" checked={active} onChange={(event) => setActive(event.target.checked)} />
                Active
              </label>
              <div className="flex gap-2">
                <button className="rounded-lg bg-emerald-700 px-4 py-2 font-semibold text-white hover:bg-emerald-800 disabled:opacity-60" disabled={saving}>
                  {saving ? "Saving…" : editingId ? "Save changes" : "Add subject"}
                </button>
                {editingId && (
                  <button
                    type="button"
                    className="rounded-lg border border-slate-300 px-4 py-2 hover:bg-slate-100"
                    onClick={() => { setEditingId(null); setSubjectName(""); setActive(true); }}
                  >
                    Cancel
                  </button>
                )}
              </div>
            </form>

            <h2 className="mb-3 mt-8 text-xl font-semibold">Enroll a student</h2>
            <form className="space-y-3" onSubmit={enrollStudent}>
              <label className="block text-sm font-medium">
                Subject
                <select
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  required
                  value={selectedSubjectId}
                  onChange={(event) => setSelectedSubjectId(event.target.value)}
                >
                  <option value="">Select a subject</option>
                  {subjects.map((subject) => <option key={subject._id} value={subject._id}>{subject.subjectName}</option>)}
                </select>
              </label>
              <label className="block text-sm font-medium">
                Student
                <select
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  required
                  value={selectedStudentId}
                  onChange={(event) => setSelectedStudentId(event.target.value)}
                >
                  <option value="">Select a student</option>
                  {students.map((student) => (
                    <option key={student.studentId} value={student.studentId}>
                      {student.studentId} · {student.studentName}
                    </option>
                  ))}
                </select>
              </label>
              <button className="rounded-lg border border-emerald-700 px-4 py-2 font-semibold text-emerald-800 hover:bg-emerald-50">
                Enroll student
              </button>
            </form>
          </section>

          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-4 text-xl font-semibold">Subjects and enrolled students</h2>
            {message && <p className="mb-4 rounded-lg bg-amber-50 p-3 text-amber-900" role="status">{message}</p>}
            {loading ? (
              <p className="py-8 text-center text-slate-500">Loading subjects…</p>
            ) : subjects.length === 0 ? (
              <p className="py-8 text-center text-slate-500">No subjects found.</p>
            ) : (
              <div className="space-y-4">
                {subjects.map((subject) => (
                  <article className="rounded-lg border border-slate-200 p-4" key={subject._id}>
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <h3 className="font-semibold">{subject.subjectName}</h3>
                        <p className={`mt-1 text-sm font-medium ${subject.active ? "text-emerald-700" : "text-slate-500"}`}>
                          {subject.active ? "Active" : "Inactive"} · {subject.students?.length ?? subject.enrollmentCount} enrolled
                        </p>
                      </div>
                      <button
                        className="font-semibold text-emerald-800 hover:underline"
                        onClick={() => { setEditingId(subject._id); setSubjectName(subject.subjectName); setActive(subject.active); }}
                      >
                        Edit
                      </button>
                    </div>
                    <ul className="mt-3 divide-y divide-slate-100">
                      {(subject.students ?? []).map((student) => (
                        <li className="flex flex-wrap justify-between gap-2 py-2 text-sm" key={student.studentId}>
                          <span><span className="font-mono">{student.studentId}</span> · {student.studentName}</span>
                          <button
                            className="text-rose-700 hover:underline"
                            onClick={() => void removeEnrollment(student.studentId, subject._id)}
                          >
                            Remove
                          </button>
                        </li>
                      ))}
                      {subject.students?.length === 0 && <li className="py-2 text-sm text-slate-500">No students enrolled.</li>}
                    </ul>
                  </article>
                ))}
              </div>
            )}
          </section>
        </div>
      </div>
    </main>
  );
}
