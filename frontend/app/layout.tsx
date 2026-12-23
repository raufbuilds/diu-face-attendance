import "./globals.css";
import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "DIU Smart Attendance Management System",
  description: "University attendance and student management system for Daffodil International University.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body
        className="min-h-screen bg-slate-50 text-slate-900"
        suppressHydrationWarning
      >
        {children}
      </body>
    </html>
  );
}
