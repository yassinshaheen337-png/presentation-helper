import { useMutation, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Languages, Loader2, Moon, Sun } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, CardTitle, PageHeader } from "@/components/ui/card";
import { FieldError, Input, Label, Select, Textarea } from "@/components/ui/field";
import { errorMessage, useConfig, useCurrentUser } from "@/hooks/useAuth";
import { api } from "@/services/api";
import { usePreferences, useT } from "@/stores/preferences";

export function SettingsPage() {
  const { t, locale } = useT();
  const user = useCurrentUser();
  const config = useConfig();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { theme, setTheme, setLocale } = usePreferences();

  const [displayName, setDisplayName] = useState("");
  const [academicTitle, setAcademicTitle] = useState("");
  const [institution, setInstitution] = useState("");
  const [department, setDepartment] = useState("");
  const [bio, setBio] = useState("");
  const [contentLanguage, setContentLanguage] = useState<"ar" | "en">("ar");
  const [saved, setSaved] = useState(false);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [passwordMessage, setPasswordMessage] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    setDisplayName(user.display_name);
    setAcademicTitle(user.profile?.academic_title ?? "");
    setInstitution(user.profile?.institution ?? "");
    setDepartment(user.profile?.department ?? "");
    setBio(user.profile?.bio ?? "");
    setContentLanguage((user.profile?.preferred_language as "ar" | "en") ?? "ar");
  }, [user]);

  const saveProfile = useMutation({
    mutationFn: async () => {
      await api.auth.updateDisplayName(displayName.trim());
      return api.auth.updateProfile({
        academic_title: academicTitle,
        institution,
        department,
        preferred_language: contentLanguage,
        bio,
      });
    },
    onSuccess: () => {
      setSaved(true);
      void queryClient.invalidateQueries({ queryKey: ["auth"] });
      window.setTimeout(() => setSaved(false), 2500);
    },
  });

  const changePassword = useMutation({
    mutationFn: () => api.auth.changePassword(currentPassword, newPassword),
    onSuccess: () => {
      setPasswordMessage(t("settings.passwordChanged"));
      setCurrentPassword("");
      setNewPassword("");
      queryClient.clear();
      window.setTimeout(() => navigate("/login", { replace: true }), 1800);
    },
  });

  return (
    <div>
      <PageHeader title={t("settings.title")} description={t("settings.subtitle")} />

      <div className="grid gap-4 lg:grid-cols-[1.4fr_1fr]">
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>{t("settings.profile")}</CardTitle>
            </CardHeader>
            <CardBody className="grid gap-4 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <Label htmlFor="display-name">{t("settings.displayName")}</Label>
                <Input id="display-name" value={displayName} onChange={(event) => setDisplayName(event.target.value)} maxLength={120} />
              </div>
              <div>
                <Label htmlFor="academic-title">{t("settings.title_field")}</Label>
                <Input id="academic-title" value={academicTitle} onChange={(event) => setAcademicTitle(event.target.value)} maxLength={120} />
              </div>
              <div>
                <Label htmlFor="department">{t("settings.department")}</Label>
                <Input id="department" value={department} onChange={(event) => setDepartment(event.target.value)} maxLength={200} />
              </div>
              <div className="sm:col-span-2">
                <Label htmlFor="institution">{t("settings.institution")}</Label>
                <Input id="institution" value={institution} onChange={(event) => setInstitution(event.target.value)} maxLength={200} />
              </div>
              <div>
                <Label htmlFor="content-language">{t("settings.defaultContentLanguage")}</Label>
                <Select
                  id="content-language"
                  value={contentLanguage}
                  onChange={(event) => setContentLanguage(event.target.value as "ar" | "en")}
                >
                  <option value="ar">{t("common.arabic")}</option>
                  <option value="en">{t("common.english")}</option>
                </Select>
              </div>
              <div className="sm:col-span-2">
                <Label htmlFor="bio">{t("settings.bio")}</Label>
                <Textarea id="bio" value={bio} onChange={(event) => setBio(event.target.value)} rows={4} maxLength={2000} dir="auto" />
              </div>
              <div className="sm:col-span-2 flex items-center gap-3">
                <Button onClick={() => saveProfile.mutate()} disabled={saveProfile.isPending || !displayName.trim()}>
                  {saveProfile.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                  {saveProfile.isPending ? t("common.saving") : t("common.save")}
                </Button>
                {saved ? (
                  <span className="inline-flex items-center gap-1 text-xs text-ok">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    {t("settings.saved")}
                  </span>
                ) : null}
                {saveProfile.isError ? <FieldError>{errorMessage(saveProfile.error)}</FieldError> : null}
              </div>
            </CardBody>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{t("settings.password")}</CardTitle>
            </CardHeader>
            <CardBody className="grid gap-4 sm:grid-cols-2">
              <div>
                <Label htmlFor="current-password">{t("settings.currentPassword")}</Label>
                <Input
                  id="current-password"
                  type="password"
                  autoComplete="current-password"
                  value={currentPassword}
                  onChange={(event) => setCurrentPassword(event.target.value)}
                  dir="ltr"
                />
              </div>
              <div>
                <Label htmlFor="new-password">{t("settings.newPassword")}</Label>
                <Input
                  id="new-password"
                  type="password"
                  autoComplete="new-password"
                  value={newPassword}
                  onChange={(event) => setNewPassword(event.target.value)}
                  minLength={10}
                  dir="ltr"
                />
                <p className="mt-1 text-[11px] text-muted">{t("auth.passwordHint")}</p>
              </div>
              <div className="sm:col-span-2 space-y-2">
                <Button
                  onClick={() => changePassword.mutate()}
                  disabled={!currentPassword || newPassword.length < 10 || changePassword.isPending}
                >
                  {changePassword.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                  {t("settings.changePassword")}
                </Button>
                {passwordMessage ? <p className="text-xs text-ok">{passwordMessage}</p> : null}
                {changePassword.isError ? <FieldError>{errorMessage(changePassword.error)}</FieldError> : null}
              </div>
            </CardBody>
          </Card>
        </div>

        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>{t("settings.appearance")}</CardTitle>
            </CardHeader>
            <CardBody className="space-y-4">
              <div>
                <Label>{t("settings.interfaceLanguage")}</Label>
                <div className="flex gap-2">
                  <Button variant={locale === "ar" ? "primary" : "secondary"} size="sm" onClick={() => setLocale("ar")}>
                    <Languages className="h-3.5 w-3.5" />
                    {t("common.arabic")}
                  </Button>
                  <Button variant={locale === "en" ? "primary" : "secondary"} size="sm" onClick={() => setLocale("en")}>
                    {t("common.english")}
                  </Button>
                </div>
              </div>
              <div>
                <Label>{t("common.theme")}</Label>
                <div className="flex gap-2">
                  <Button variant={theme === "light" ? "primary" : "secondary"} size="sm" onClick={() => setTheme("light")}>
                    <Sun className="h-3.5 w-3.5" />
                    {t("common.light")}
                  </Button>
                  <Button variant={theme === "dark" ? "primary" : "secondary"} size="sm" onClick={() => setTheme("dark")}>
                    <Moon className="h-3.5 w-3.5" />
                    {t("common.dark")}
                  </Button>
                </div>
              </div>
            </CardBody>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>{t("settings.installation")}</CardTitle>
            </CardHeader>
            <CardBody className="space-y-2.5 text-sm">
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted">{t("settings.ai")}</span>
                <Badge tone={config.data?.ai_available ? "ok" : "neutral"}>
                  {config.data?.ai_available ? config.data.ai_provider : t("settings.aiNone")}
                </Badge>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted">{t("settings.ocr")}</span>
                <Badge tone={config.data?.ocr_available ? "ok" : "warn"}>
                  {config.data?.ocr_available ? t("settings.ocrAvailable") : t("settings.ocrNone")}
                </Badge>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted">{t("settings.google")}</span>
                <Badge tone={config.data?.google_oauth_enabled ? "ok" : "neutral"}>
                  {config.data?.google_oauth_enabled ? t("settings.enabled") : t("settings.disabled")}
                </Badge>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted">{t("settings.registration")}</span>
                <Badge tone={config.data?.registration_enabled ? "ok" : "neutral"}>
                  {config.data?.registration_enabled ? t("settings.enabled") : t("settings.disabled")}
                </Badge>
              </div>
            </CardBody>
          </Card>

          {user ? (
            <Card>
              <CardBody className="space-y-1 text-xs text-muted">
                <p>
                  <span className="text-ink">{user.workspace_name}</span>
                </p>
                <p dir="ltr">{user.email}</p>
                <p className="capitalize">{user.role}</p>
              </CardBody>
            </Card>
          ) : null}
        </div>
      </div>
    </div>
  );
}
