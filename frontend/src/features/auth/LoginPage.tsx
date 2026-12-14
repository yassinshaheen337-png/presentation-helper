import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { FieldError, Input, Label } from "@/components/ui/field";
import { useConfig, useLogin, errorMessage } from "@/hooks/useAuth";
import { useT } from "@/stores/preferences";
import { AuthLayout, SubmitButton } from "./AuthLayout";

const GOOGLE_ERRORS: Record<string, string> = {
  google_disabled: "Google sign-in is not configured on this installation.",
  google_cancelled: "Google sign-in was cancelled.",
  google_state: "The sign-in request expired. Please try again.",
  google_exchange: "Google could not complete the sign-in. Please try again.",
  google_email: "Google did not return a verified email address.",
};

export function LoginPage() {
  const { t } = useT();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = params.get("next") || "/dashboard";
  const oauthError = params.get("error");
  const config = useConfig();
  const login = useLogin();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setFormError(null);
    if (!email.trim() || !password) {
      setFormError(t("error.invalid_input"));
      return;
    }
    login.mutate(
      { email: email.trim(), password },
      {
        onSuccess: () => navigate(next.startsWith("/") ? next : "/dashboard", { replace: true }),
        onError: (error) => setFormError(errorMessage(error)),
      },
    );
  };

  return (
    <AuthLayout title={t("auth.welcome")} subtitle={t("auth.localNote")}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        {oauthError ? (
          <p className="rounded-md border border-danger/20 bg-danger-soft px-3 py-2 text-xs text-danger" role="alert">
            {GOOGLE_ERRORS[oauthError] ?? t("common.error")}
          </p>
        ) : null}

        <div>
          <Label htmlFor="email">{t("auth.email")}</Label>
          <Input
            id="email"
            name="email"
            type="email"
            autoComplete="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
            dir="ltr"
          />
        </div>

        <div>
          <Label htmlFor="password">{t("auth.password")}</Label>
          <Input
            id="password"
            name="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
            dir="ltr"
          />
        </div>

        <FieldError>{formError ?? (login.isError ? errorMessage(login.error) : undefined)}</FieldError>

        <SubmitButton pending={login.isPending}>{t("auth.signin")}</SubmitButton>

        {config.data?.google_oauth_enabled ? (
          <>
            <div className="flex items-center gap-3 py-1">
              <span className="h-px flex-1 bg-line" />
              <span className="text-[11px] uppercase tracking-wider text-muted">{t("common.or")}</span>
              <span className="h-px flex-1 bg-line" />
            </div>
            <a
              href="/api/v1/auth/google/login"
              className="flex h-10 w-full items-center justify-center gap-2 rounded-md border border-line bg-surface text-sm font-medium text-ink hover:bg-elevated"
            >
              {t("auth.google")}
            </a>
          </>
        ) : null}

        {config.data?.registration_enabled !== false ? (
          <p className="pt-1 text-center text-xs text-muted">
            {t("auth.noAccount")}{" "}
            <Link to="/register" className="font-medium text-accent hover:underline">
              {t("auth.signup")}
            </Link>
          </p>
        ) : (
          <p className="rounded-md bg-elevated px-3 py-2 text-center text-xs text-muted">
            {t("auth.registrationClosed")}
          </p>
        )}
      </form>

      <p className="mt-6 text-center text-[11px] text-muted">{t("auth.demoHint")}</p>
    </AuthLayout>
  );
}
