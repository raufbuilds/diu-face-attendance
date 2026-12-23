"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { 
  UserPlus, 
  Mail, 
  Lock, 
  User, 
  GraduationCap, 
  BookOpen,
  ArrowLeft,
  Home,
  LogIn
} from "lucide-react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:5000";

export default function SignUpPage() {
  const router = useRouter();
  const [formData, setFormData] = useState({
    username: "",
    email: "",
    password: "",
    userType: "student"
  });
  const [status, setStatus] = useState("");
  const [isLoading, setIsLoading] = useState(false);

  const handleChange = (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => {
    setFormData(prev => ({ ...prev, [e.target.name]: e.target.value }));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (![formData.username, formData.email, formData.password].every((value) => value.trim())) {
      setStatus("Username, email, and password are required.");
      return;
    }

    setIsLoading(true);
    setStatus("Registering...");

    try {
      const res = await fetch(`${API_BASE}/api/signup`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(formData),
      });
      const data = await res.json();

      if (data.success) {
        setStatus("Registration successful! Redirecting...");
        setTimeout(() => router.push("/signin"), 1500);
      } else {
        setStatus(data.error || "Registration failed");
      }
    } catch {
      setStatus("Error connecting to server");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Animated background elements */}
      {/* Header */}
      <header className="bg-white/80 backdrop-blur-lg border-b-2 border-slate-200 relative z-10">
        <div className="px-6 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-4">
              <button
                onClick={() => router.push("/")}
                className="flex items-center gap-2 px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl transition-all border-2 border-slate-300 hover:scale-105 transform duration-300 shadow-md hover:shadow-lg"
              >
                <ArrowLeft className="w-5 h-5" />
                <span className="font-medium">Back to Home</span>
              </button>
              
              <div className="flex items-center gap-3">
                <div className="p-3 bg-emerald-800 rounded-xl">
                  <UserPlus className="w-6 h-6 text-white" />
                </div>
                <div>
                <h1 className="text-2xl sm:text-3xl font-bold text-slate-800">Create an account</h1>
                <p className="text-slate-600 text-sm font-medium">DIU Smart Attendance Management System</p>
                </div>
              </div>
            </div>

            <button
              onClick={() => router.push("/")}
              className="flex items-center gap-2 px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl transition-all border-2 border-slate-300 hover:scale-105 transform duration-300 shadow-md hover:shadow-lg"
            >
              <Home className="w-5 h-5" />
              <span className="font-medium">Home</span>
            </button>
          </div>
        </div>
      </header>

      <main className="flex items-center justify-center p-4 sm:p-6 relative z-10">
        <div className="w-full max-w-md">
          {/* Sign Up Form */}
          <div className="bg-white/80 backdrop-blur-lg rounded-2xl p-6 sm:p-8 border-2 border-slate-200 shadow-xl mt-8">
            <form onSubmit={handleSubmit} className="space-y-6">
              {/* User Type Selection */}
              <div className="bg-slate-50 rounded-xl p-4 border border-slate-200">
                <label className="block text-slate-700 text-sm font-semibold mb-3 flex items-center gap-2">
                  <User className="w-4 h-4 text-emerald-800" />
                  Sign up as:
                </label>
                <div className="grid grid-cols-2 gap-3">
                  <button
                    type="button"
                    onClick={() => setFormData(prev => ({ ...prev, userType: "student" }))}
                    className={`p-3 rounded-xl border-2 transition-all duration-300 flex items-center justify-center gap-2 text-sm font-semibold hover:scale-105 ${
                      formData.userType === "student" 
                        ? "bg-emerald-50 border-emerald-700 text-emerald-900"
                        : "bg-white border-slate-200 text-slate-600 hover:border-slate-300"
                    }`}
                  >
                    <GraduationCap className="w-4 h-4" />
                    Student
                  </button>
                  <button
                    type="button"
                    onClick={() => setFormData(prev => ({ ...prev, userType: "teacher" }))}
                    className={`p-3 rounded-xl border-2 transition-all duration-300 flex items-center justify-center gap-2 text-sm font-semibold hover:scale-105 ${
                      formData.userType === "teacher"
                        ? "bg-emerald-50 border-emerald-700 text-emerald-900"
                        : "bg-white border-slate-200 text-slate-600 hover:border-slate-300"
                    }`}
                  >
                    <BookOpen className="w-4 h-4" />
                    Teacher
                  </button>
                </div>
              </div>

              {/* Username Input */}
              <div>
                <label className="block text-slate-700 text-sm font-semibold mb-2">
                  Username
                </label>
                <div className="relative">
                  <User className="absolute left-3 top-1/2 transform -translate-y-1/2 w-5 h-5 text-slate-400" />
                  <input
                    name="username"
                    type="text"
                    placeholder="Choose a unique username"
                    required
                    value={formData.username}
                    onChange={handleChange}
                    className="w-full bg-white border-2 border-slate-200 rounded-xl pl-12 pr-4 py-3 text-slate-800 placeholder-slate-400 focus:outline-none focus:border-emerald-700 focus:ring-2 focus:ring-emerald-100 transition-all duration-300"
                  />
                </div>
              </div>

              {/* Email Input */}
              <div>
                <label className="block text-slate-700 text-sm font-semibold mb-2">
                  Email Address
                </label>
                <div className="relative">
                  <Mail className="absolute left-3 top-1/2 transform -translate-y-1/2 w-5 h-5 text-slate-400" />
                  <input
                    name="email"
                    type="email"
                    placeholder="Enter your email address"
                    required
                    value={formData.email}
                    onChange={handleChange}
                    className="w-full bg-white border-2 border-slate-200 rounded-xl pl-12 pr-4 py-3 text-slate-800 placeholder-slate-400 focus:outline-none focus:border-emerald-700 focus:ring-2 focus:ring-emerald-100 transition-all duration-300"
                  />
                </div>
              </div>

              {/* Password Input */}
              <div>
                <label className="block text-slate-700 text-sm font-semibold mb-2">
                  Password
                </label>
                <div className="relative">
                  <Lock className="absolute left-3 top-1/2 transform -translate-y-1/2 w-5 h-5 text-slate-400" />
                  <input
                    name="password"
                    type="password"
                    placeholder="Create a strong password"
                    required
                    value={formData.password}
                    onChange={handleChange}
                    className="w-full bg-white border-2 border-slate-200 rounded-xl pl-12 pr-4 py-3 text-slate-800 placeholder-slate-400 focus:outline-none focus:border-emerald-700 focus:ring-2 focus:ring-emerald-100 transition-all duration-300"
                  />
                </div>
              </div>

              {/* Sign Up Button */}
              <button
                type="submit"
                disabled={isLoading}
                className="w-full rounded-xl bg-emerald-800 py-4 font-semibold text-white transition-colors hover:bg-emerald-900 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {isLoading ? (
                  <>
                    <div className="animate-spin rounded-full h-5 w-5 border-b-2 border-white"></div>
                    Creating Account...
                  </>
                ) : (
                  <>
                    <UserPlus className="w-5 h-5" />
                    Create {formData.userType === 'teacher' ? 'Teacher' : 'Student'} Account
                  </>
                )}
              </button>
            </form>

            {/* Status Message */}
            {status && (
              <div className={`mt-6 p-4 rounded-xl text-center border-2 transition-all duration-300 ${
                status.includes("successful") 
                  ? "bg-emerald-50 text-emerald-700 border-emerald-200" 
                  : status.includes("Error") || status.includes("failed")
                  ? "bg-red-50 text-red-700 border-red-200"
                  : "bg-purple-50 text-purple-700 border-purple-200"
              }`}>
                {status}
              </div>
            )}

            {/* Sign In Link */}
            <div className="mt-6 pt-6 border-t border-slate-200 text-center">
              <button
                onClick={() => router.push("/signin")}
                className="inline-flex items-center gap-2 font-semibold text-emerald-800 transition-colors hover:text-emerald-950"
              >
                <LogIn className="w-4 h-4" />
                Already have an account? Sign in
              </button>
            </div>
          </div>

          {/* Demo Info */}
          <div className="mt-6 text-center">
            <p className="text-slate-500 text-sm font-medium">
              Face Recognition Attendance System
            </p>
          </div>
        </div>
      </main>
    </div>
  );
}