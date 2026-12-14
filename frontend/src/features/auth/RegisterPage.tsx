import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { FieldError, Input, Label } from "@/components/ui/field";
import { errorMessage, useConfig, useRegister } from "@/hooks/useAuth";
import { useT } from "@/stores/preferences";
import { AuthLayout, SubmitButton } from "./AuthLayout";

export function RegisterPage() {
  const { t, locale } = useT();
  const navigate = useNavigate();
  const config = useConfig();
  const register = useRegister();

  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setFormError(null);
    if (!displayName.trim() || !email.trim()) {
      setFormError(t("error.invalid_input"));
      return;
    }
    if (password.length < 10) {
      setFormError(t("auth.passwordHint"));
      return;
    }
    register.mutate(
      { display_name: displayName.trim(), email: email.trim(), password, locale },
      {
        onSuccess: () => navigate("/dashboard", { replace: true }),
        onError: (error) => setFormError(errorMessage(error)),
      },
    );
  };

  if (config.data && !config.data.registration_enabled) {
    return (
      <AuthLayout title={t("auth.createTitle")} subtitle={t("auth.localNote")}>
        <p className="rounded-md border border-warn/20 bg-warn-soft px-3 py-2.5 text-sm text-warn">
          {t("auth.registrationClosed")}
        </p>
        <p className="mt-4 text-center text-xs text-muted">
          <Link to="/login" className="font-medium text-accent hover:underline">
            {t("auth.signin")}
          </Link>
        </p>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout title={t("auth.createTitle")} subtitle={t("auth.localNote")}>
      <form onSubmit={submit} className="space-y-4" noValidate>
        <div>
          <Label htmlFor="name">{t("auth.name")}</Label>
          <Input
            id="name"
            name="name"
            value={displayName}
            onChange={(event) => setDisplayName(event.target.value)}
            autoComplete="name"
            maxLength={120}
            required
          />
        </div>

        <div>
          <Label htmlFor="email">{t("auth.email")}</Label>
          <Input
            id="email"
            name="email"
            type="email"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            autoComplete="email"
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
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="new-password"
            minLength={10}
            required
            dir="ltr"
          />
          <p className="mt-1 text-[11px] text-muted">{t("auth.passwordHint")}</p>
        </div>

        <FieldError>{formError ?? (register.isError ? errorMessage(register.error) : undefined)}</FieldError>

        <SubmitButton pending={register.isPending}>{t("auth.signup")}</SubmitButton>

        <p className="pt-1 text-center text-xs text-muted">
          {t("auth.haveAccount")}{" "}
          <Link to="/login" className="font-medium text-accent hover:underline">
            {t("auth.signin")}
          </Link>
        </p>
      </form>
    </AuthLayout>
  );
}
