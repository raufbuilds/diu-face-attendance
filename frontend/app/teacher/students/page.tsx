"use client";

import { ChangeEvent, FormEvent, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import MultiCameraCapture from "../../components/MultiCameraCapture";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:5000";

interface Student {
  studentId: string;
  studentName: string;
  section: string;
  academicSession: string;
  faceRegistered?: boolean;
}

const emptyStudent: Student = {
  studentId: "",
  studentName: "",
  section: "",
  academicSession: "",
};

export default function StudentManagementPage() {
  const [students, setStudents] = useState<Student[]>([]);
  const [form, setForm] = useState<Student>(emptyStudent);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [faceStudent, setFaceStudent] = useState<Student | null>(null);
  const [replaceExisting, setReplaceExisting] = useState(false);
  const [faceStatus, setFaceStatus] = useState("");
  const [faceSaving, setFaceSaving] = useState(false);
  const [captureGeneration, setCaptureGeneration] = useState(0);
  const [csvBusy, setCsvBusy] = useState(false);
  const csvInputRef = useRef<HTMLInputElement>(null);

  const loadStudents = useCallback(async (term = "") => {
    setLoading(true);
    try {
      const query = term ? `?search=${encodeURIComponent(term)}` : "";
      const response = await fetch(`${API_BASE}/api/management/students${query}`, {
        credentials: "include",
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Unable to load students");
      setStudents(result.students);
      setMessage("");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Unable to load students");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadStudents();
  }, [loadStudents]);

  const submitStudent = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setSaving(true);
    setMessage("");
    try {
      const url = editingId
        ? `${API_BASE}/api/management/students/${encodeURIComponent(editingId)}`
        : `${API_BASE}/api/management/students`;
      const response = await fetch(url, {
        method: editingId ? "PUT" : "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(form),
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Unable to save student");
      setForm(emptyStudent);
      setEditingId(null);
      setMessage(editingId ? "Student updated." : "Student added.");
      await loadStudents(search);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Unable to save student");
    } finally {
      setSaving(false);
    }
  };

  const exportStudentsCsv = async () => {
    setCsvBusy(true);
    setMessage("");
    try {
      const response = await fetch(`${API_BASE}/api/management/students/csv/export`, {
        credentials: "include",
      });
      if (!response.ok) {
        const result = await response.json();
        throw new Error(result.error || "Unable to export CSV");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "students.csv";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      setMessage("Student CSV downloaded.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Unable to export CSV");
    } finally {
      setCsvBusy(false);
    }
  };

  const importStudentsCsv = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    setCsvBusy(true);
    setMessage("");
    const formData = new FormData();
    formData.append("file", file);
    try {
      const response = await fetch(`${API_BASE}/api/management/students/csv/import`, {
        method: "POST",
        credentials: "include",
        body: formData,
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Unable to import CSV");
      setMessage(result.message);
      await loadStudents(search);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Unable to import CSV");
    } finally {
      setCsvBusy(false);
    }
  };

  const editStudent = (student: Student) => {
    setEditingId(student.studentId);
    setForm({ ...student });
    setMessage("");
  };

  const openFaceRegistration = (student: Student) => {
    setFaceStudent(student);
    setReplaceExisting(false);
    setFaceStatus("");
    setCaptureGeneration((generation) => generation + 1);
  };

  const registerFace = async (images: string[]) => {
    if (!faceStudent) return;
    setFaceSaving(true);
    setFaceStatus("Checking captures and saving face profile…");
    try {
      const response = await fetch(
        `${API_BASE}/api/management/students/${encodeURIComponent(faceStudent.studentId)}/face-profile`,
        {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ images, replaceExisting }),
        },
      );
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Face registration failed");
      setStudents((current) => current.map((student) =>
        student.studentId === faceStudent.studentId
          ? { ...student, faceRegistered: true }
          : student,
      ));
      setFaceStatus(`Face profile registered for ${faceStudent.studentName}.`);
    } catch (error) {
      setFaceStatus(error instanceof Error ? error.message : "Face registration failed");
    } finally {
      setFaceSaving(false);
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
            <h1 className="mt-1 text-3xl font-bold">Student Management</h1>
            <p className="mt-2 text-slate-600">Manage university student profiles.</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 font-medium hover:bg-slate-100 disabled:opacity-60"
              onClick={exportStudentsCsv}
              disabled={csvBusy}
            >
              Download CSV
            </button>
            <button
              type="button"
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 font-medium hover:bg-slate-100 disabled:opacity-60"
              onClick={() => csvInputRef.current?.click()}
              disabled={csvBusy}
            >
              {csvBusy ? "Processing…" : "Import CSV"}
            </button>
            <input
              ref={csvInputRef}
              className="hidden"
              type="file"
              accept=".csv,text/csv"
              onChange={importStudentsCsv}
            />
            <Link className="rounded-lg border border-slate-300 bg-white px-4 py-2 font-medium hover:bg-slate-100" href="/teacher/dashboard">
              Teacher dashboard
            </Link>
          </div>
        </header>

        <section className="mb-8 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="mb-4 text-xl font-semibold">{editingId ? "Edit student" : "Add student"}</h2>
          <form className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" onSubmit={submitStudent}>
            <label className="text-sm font-medium">
              Student ID
              <input
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                required
                maxLength={32}
                pattern="[A-Za-z0-9][A-Za-z0-9-]{0,31}"
                value={form.studentId}
                onChange={(event) => setForm({ ...form, studentId: event.target.value })}
                readOnly={Boolean(editingId)}
                title="Use letters, numbers, or hyphens; leading zeros are preserved."
              />
            </label>
            <label className="text-sm font-medium">
              Student name
              <input
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                required
                maxLength={100}
                value={form.studentName}
                onChange={(event) => setForm({ ...form, studentName: event.target.value })}
              />
            </label>
            <label className="text-sm font-medium">
              Section
              <input
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                required
                maxLength={32}
                value={form.section}
                onChange={(event) => setForm({ ...form, section: event.target.value })}
              />
            </label>
            <label className="text-sm font-medium">
              Academic session
              <input
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                required
                maxLength={40}
                value={form.academicSession}
                onChange={(event) => setForm({ ...form, academicSession: event.target.value })}
              />
            </label>
            <div className="flex gap-2 sm:col-span-2 lg:col-span-4">
              <button className="rounded-lg bg-emerald-700 px-4 py-2 font-semibold text-white hover:bg-emerald-800 disabled:opacity-60" disabled={saving}>
                {saving ? "Saving…" : editingId ? "Save changes" : "Add student"}
              </button>
              {editingId && (
                <button
                  type="button"
                  className="rounded-lg border border-slate-300 px-4 py-2 hover:bg-slate-100"
                  onClick={() => { setEditingId(null); setForm(emptyStudent); }}
                >
                  Cancel
                </button>
              )}
            </div>
          </form>
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
            <h2 className="text-xl font-semibold">Students</h2>
            <form
              className="flex gap-2"
              onSubmit={(event) => { event.preventDefault(); void loadStudents(search); }}
            >
              <label className="sr-only" htmlFor="student-search">Search students</label>
              <input
                id="student-search"
                className="rounded-lg border border-slate-300 px-3 py-2"
                placeholder="Search ID or name"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
              <button className="rounded-lg border border-slate-300 px-4 py-2 font-medium hover:bg-slate-100">Search</button>
            </form>
          </div>
          {message && <p className="mb-4 rounded-lg bg-amber-50 p-3 text-amber-900" role="status">{message}</p>}
          {loading ? (
            <p className="py-8 text-center text-slate-500">Loading students…</p>
          ) : students.length === 0 ? (
            <p className="py-8 text-center text-slate-500">No students found.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead className="border-b bg-slate-50 text-slate-600">
                  <tr><th className="p-3">Student ID</th><th className="p-3">Name</th><th className="p-3">Section</th><th className="p-3">Academic session</th><th className="p-3">Face profile</th><th className="p-3">Actions</th></tr>
                </thead>
                <tbody>
                  {students.map((student) => (
                    <tr className="border-b last:border-0" key={student.studentId}>
                      <td className="p-3 font-mono">{student.studentId}</td>
                      <td className="p-3">{student.studentName}</td>
                      <td className="p-3">{student.section}</td>
                      <td className="p-3">{student.academicSession}</td>
                      <td className="p-3">
                        <span className={student.faceRegistered ? "font-medium text-emerald-700" : "text-slate-500"}>
                          {student.faceRegistered ? "Registered" : "Not registered"}
                        </span>
                      </td>
                      <td className="p-3">
                        <div className="flex flex-wrap gap-3">
                          <button className="font-semibold text-emerald-800 hover:underline" onClick={() => editStudent(student)}>Edit</button>
                          <button className="font-semibold text-indigo-800 hover:underline" onClick={() => openFaceRegistration(student)}>
                            {student.faceRegistered ? "Update Face" : "Register Face"}
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {faceStudent && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4" role="dialog" aria-modal="true" aria-labelledby="face-registration-title">
            <section className="max-h-[95vh] w-full max-w-2xl overflow-y-auto rounded-2xl bg-white p-5 shadow-2xl sm:p-7">
              <div className="mb-5 flex items-start justify-between gap-4">
                <div>
                  <p className="text-sm font-semibold uppercase tracking-wide text-indigo-700">Student face profile</p>
                  <h2 id="face-registration-title" className="mt-1 text-2xl font-bold">{faceStudent.studentName}</h2>
                  <p className="font-mono text-sm text-slate-600">{faceStudent.studentId}</p>
                </div>
                <button className="rounded-lg border border-slate-300 px-3 py-2 hover:bg-slate-100" onClick={() => setFaceStudent(null)}>Close</button>
              </div>

              {faceStudent.faceRegistered && (
                <label className="mb-5 flex items-start gap-3 rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-950">
                  <input className="mt-1" type="checkbox" checked={replaceExisting} onChange={(event) => setReplaceExisting(event.target.checked)} />
                  <span>I explicitly confirm replacing this student&apos;s existing face profile.</span>
                </label>
              )}

              <p className="mb-4 text-sm text-slate-600">
                Allow camera access, then capture five clear samples while following the prompts. Face images are checked and converted to embeddings on the server; raw images are not stored.
              </p>
              {!faceStudent.faceRegistered || replaceExisting ? (
                <MultiCameraCapture key={`${faceStudent.studentId}-${captureGeneration}`} onCapture={registerFace} />
              ) : (
                <p className="rounded-lg bg-slate-100 p-4 text-sm text-slate-700">Confirm replacement above to open the camera.</p>
              )}
              {faceStatus && <p className="mt-4 rounded-lg bg-slate-50 p-3 text-sm text-slate-800" role="status">{faceStatus}</p>}
              {faceStatus && faceStatus !== "Checking captures and saving face profile…" && (
                <button
                  className="mt-4 rounded-lg border border-slate-300 px-4 py-2 font-medium hover:bg-slate-100 disabled:opacity-50"
                  disabled={faceSaving}
                  onClick={() => { setFaceStatus(""); setCaptureGeneration((generation) => generation + 1); }}
                >
                  Try again
                </button>
              )}
            </section>
          </div>
        )}
      </div>
    </main>
  );
}
