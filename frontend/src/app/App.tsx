import { Loader2 } from "lucide-react";
import type { ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AppShell } from "@/components/AppShell";
import { useAuthStatus } from "@/hooks/useAuth";
import { AdminPage } from "@/features/admin/AdminPage";
import { LoginPage } from "@/features/auth/LoginPage";
import { RegisterPage } from "@/features/auth/RegisterPage";
import { BookWorkspacePage } from "@/features/books/BookWorkspacePage";
import { DashboardPage } from "@/features/dashboard/DashboardPage";
import { LibraryPage } from "@/features/library/LibraryPage";
import { UploadPage } from "@/features/library/UploadPage";
import { PresentationEditorPage } from "@/features/presentations/PresentationEditorPage";
import { PresentationSetupPage } from "@/features/presentations/PresentationSetupPage";
import { PresentationsPage } from "@/features/presentations/PresentationsPage";
import { VerificationPage } from "@/features/verification/VerificationPage";
import { SettingsPage } from "@/features/settings/SettingsPage";

function FullPageLoader() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas text-muted">
      <Loader2 className="h-5 w-5 animate-spin" />
      <span className="ms-2 text-sm">Loading…</span>
    </div>
  );
}

function Protected({ children }: { children: ReactNode }) {
  const { data, isLoading } = useAuthStatus();
  const location = useLocation();
  if (isLoading) return <FullPageLoader />;
  if (!data?.authenticated) {
    return <Navigate to={`/login?next=${encodeURIComponent(location.pathname)}`} replace />;
  }
  return <>{children}</>;
}

function GuestOnly({ children }: { children: ReactNode }) {
  const { data, isLoading } = useAuthStatus();
  if (isLoading) return <FullPageLoader />;
  if (data?.authenticated) return <Navigate to="/dashboard" replace />;
  return <>{children}</>;
}

export function App() {
  return (
    <Routes>
      <Route
        path="/login"
        element={
          <GuestOnly>
            <LoginPage />
          </GuestOnly>
        }
      />
      <Route
        path="/register"
        element={
          <GuestOnly>
            <RegisterPage />
          </GuestOnly>
        }
      />
      <Route
        element={
          <Protected>
            <AppShell />
          </Protected>
        }
      >
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/library" element={<LibraryPage />} />
        <Route path="/library/upload" element={<UploadPage />} />
        <Route path="/books/:bookId" element={<BookWorkspacePage />} />
        <Route path="/presentations" element={<PresentationsPage />} />
        <Route path="/presentations/new" element={<PresentationSetupPage />} />
        <Route path="/presentations/new/:bookId" element={<PresentationSetupPage />} />
        <Route path="/presentations/:presentationId" element={<PresentationEditorPage />} />
        <Route path="/presentations/:presentationId/verify" element={<VerificationPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="/admin" element={<AdminPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}
