import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Database, HardDrive, Loader2, RefreshCw, ShieldCheck, Users } from "lucide-react";
import { useState } from "react";
import { Badge, Skeleton } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader, CardTitle, PageHeader } from "@/components/ui/card";
import { errorMessage, useCurrentUser } from "@/hooks/useAuth";
import { formatBytes, formatDate, statusTone } from "@/lib/format";
import { api } from "@/services/api";
import { useT } from "@/stores/preferences";
import type { TranslationKey } from "@/locales/en";

export function AdminPage() {
  const { t, locale } = useT();
  const user = useCurrentUser();
  const queryClient = useQueryClient();
  const [actionError, setActionError] = useState<string | null>(null);
  const isAdmin = user?.role === "admin" || user?.role === "owner";

  const overview = useQuery({
    queryKey: ["admin", "overview"],
    queryFn: api.admin.overview,
    enabled: isAdmin,
  });

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ["admin", "overview"] });
  };

  const retryJob = useMutation({
    mutationFn: (jobId: string) => api.admin.retryJob(jobId),
    onSuccess: refresh,
    onError: (error) => setActionError(errorMessage(error)),
  });

  const toggleUser = useMutation({
    mutationFn: (userId: string) => api.admin.toggleUser(userId),
    onSuccess: refresh,
    onError: (error) => setActionError(errorMessage(error)),
  });

  if (!isAdmin) {
    return (
      <Card>
        <CardBody className="flex flex-col items-center gap-3 py-12 text-center">
          <ShieldCheck className="h-8 w-8 text-muted" />
          <p className="text-sm text-muted">{t("admin.noAccess")}</p>
        </CardBody>
      </Card>
    );
  }

  if (overview.isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-24" />
        <Skeleton className="h-64" />
      </div>
    );
  }

  if (overview.isError || !overview.data) {
    return (
      <Card>
        <CardBody className="text-sm text-danger">{errorMessage(overview.error)}</CardBody>
      </Card>
    );
  }

  const { users, jobs, storage, audit_events: events } = overview.data;

  return (
    <div>
      <PageHeader title={t("admin.title")} description={t("admin.subtitle")} />

      {actionError ? (
        <p className="mb-4 rounded-md border border-danger/20 bg-danger-soft px-3 py-2 text-xs text-danger">{actionError}</p>
      ) : null}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {(
          [
            ["admin.books", storage.book_count, "accent"],
            ["admin.presentations", storage.presentation_count, "ok"],
            ["admin.originals", storage.originals_bytes, "neutral"],
            ["admin.pageImages", storage.page_images_bytes, "neutral"],
          ] as const
        ).map(([key, value, tone]) => (
          <Card key={key}>
            <CardBody className="space-y-1">
              <p className="flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-wider text-muted">
                <Database className="h-3 w-3" />
                {t(key)}
              </p>
              <p className={tone === "accent" ? "font-display text-xl text-accent" : "font-display text-xl text-ink"}>
                {key.startsWith("admin.originals") || key.startsWith("admin.pageImages")
                  ? formatBytes(value)
                  : value}
              </p>
            </CardBody>
          </Card>
        ))}
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card>
          <CardHeader className="flex items-center gap-2 py-3">
            <Users className="h-4 w-4 text-muted" />
            <CardTitle className="text-sm">{t("admin.users")}</CardTitle>
            <Badge tone="neutral" className="ms-auto">
              {users.length}
            </Badge>
          </CardHeader>
          <CardBody className="overflow-x-auto p-0">
            <table className="w-full min-w-[520px] text-xs">
              <thead>
                <tr className="border-b border-line text-start text-[10px] uppercase tracking-wider text-muted">
                  <th className="px-3 py-2 text-start">{t("auth.name")}</th>
                  <th className="px-3 py-2 text-start">{t("admin.books")}</th>
                  <th className="px-3 py-2 text-start">Role</th>
                  <th className="px-3 py-2 text-start">{t("admin.active")}</th>
                  <th className="px-3 py-2" />
                </tr>
              </thead>
              <tbody>
                {users.map((row) => (
                  <tr key={row.id} className="border-b border-line/60 last:border-0">
                    <td className="px-3 py-2">
                      <p className="font-medium text-ink">{row.display_name}</p>
                      <p className="text-[10px] text-muted" dir="ltr">
                        {row.email}
                      </p>
                    </td>
                    <td className="px-3 py-2 text-muted">{row.book_count}</td>
                    <td className="px-3 py-2 capitalize text-muted">{row.role}</td>
                    <td className="px-3 py-2">
                      <Badge tone={row.is_active ? "ok" : "danger"}>
                        {row.is_active ? t("admin.active") : t("admin.inactive")}
                      </Badge>
                    </td>
                    <td className="px-3 py-2 text-end">
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => toggleUser.mutate(row.id)}
                        disabled={toggleUser.isPending || row.id === user?.id}
                      >
                        {row.is_active ? t("admin.disable") : t("admin.enable")}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </CardBody>
        </Card>

        <Card>
          <CardHeader className="flex items-center gap-2 py-3">
            <HardDrive className="h-4 w-4 text-muted" />
            <CardTitle className="text-sm">{t("admin.storage")}</CardTitle>
          </CardHeader>
          <CardBody className="space-y-2 text-xs">
            {(
              [
                ["admin.originals", storage.originals_bytes],
                ["admin.pageImages", storage.page_images_bytes],
                ["admin.assets", storage.assets_bytes],
                ["admin.exports", storage.exports_bytes],
              ] as const
            ).map(([key, value]) => (
              <div key={key} className="flex items-center justify-between gap-3">
                <span className="text-muted">{t(key)}</span>
                <span className="text-ink">{formatBytes(value)}</span>
              </div>
            ))}
          </CardBody>
        </Card>
      </div>

      <Card className="mt-4">
        <CardHeader className="flex items-center gap-2 py-3">
          <RefreshCw className="h-4 w-4 text-muted" />
          <CardTitle className="text-sm">{t("admin.jobs")}</CardTitle>
        </CardHeader>
        <CardBody className="overflow-x-auto p-0">
          <table className="w-full min-w-[620px] text-xs">
            <thead>
              <tr className="border-b border-line text-[10px] uppercase tracking-wider text-muted">
                <th className="px-3 py-2 text-start">{t("deck.from")}</th>
                <th className="px-3 py-2 text-start">Type</th>
                <th className="px-3 py-2 text-start">Status</th>
                <th className="px-3 py-2 text-start">Stage</th>
                <th className="px-3 py-2 text-start">{t("common.created")}</th>
                <th className="px-3 py-2" />
              </tr>
            </thead>
            <tbody>
              {jobs.map((job) => (
                <tr key={job.id} className="border-b border-line/60 last:border-0">
                  <td className="max-w-48 truncate px-3 py-2 text-ink">{job.book_title}</td>
                  <td className="px-3 py-2 text-muted">{job.job_type}</td>
                  <td className="px-3 py-2">
                    <Badge tone={statusTone(job.status)}>
                      {t(`status.${job.status}` as TranslationKey)}
                    </Badge>
                  </td>
                  <td className="px-3 py-2 text-muted">
                    {job.stage} · {job.progress}%
                  </td>
                  <td className="px-3 py-2 text-muted">{formatDate(job.created_at, locale)}</td>
                  <td className="px-3 py-2 text-end">
                    {job.status === "failed" || job.status === "needs_review" ? (
                      <Button size="sm" variant="ghost" onClick={() => retryJob.mutate(job.id)} disabled={retryJob.isPending}>
                        {retryJob.isPending ? <Loader2 className="h-3 w-3 animate-spin" /> : null}
                        {t("admin.retry")}
                      </Button>
                    ) : null}
                  </td>
                </tr>
              ))}
              {jobs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="px-3 py-6 text-center text-muted">
                    {t("common.none")}
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </CardBody>
      </Card>

      <Card className="mt-4">
        <CardHeader className="py-3">
          <CardTitle className="text-sm">{t("admin.audit")}</CardTitle>
        </CardHeader>
        <CardBody className="space-y-1.5">
          {events.length ? (
            events.map((event) => (
              <div key={event.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md bg-elevated px-2.5 py-1.5 text-[11px]">
                <span className="font-medium text-ink" dir="ltr">
                  {event.action}
                </span>
                <span className="text-muted" dir="ltr">
                  {event.target_type}/{event.target_id.slice(0, 8)}
                </span>
                <span className="text-muted">{formatDate(event.created_at, locale)}</span>
              </div>
            ))
          ) : (
            <p className="py-4 text-center text-xs text-muted">{t("common.none")}</p>
          )}
        </CardBody>
      </Card>
    </div>
  );
}
