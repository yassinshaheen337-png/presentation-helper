import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError } from "@/services/api";
import type { LoginPayload, RegisterPayload, User } from "@/types";

export function useAuthStatus() {
  return useQuery({
    queryKey: ["auth", "status"],
    queryFn: api.auth.status,
    staleTime: 30_000,
    retry: false,
  });
}

export function useCurrentUser(): User | null {
  const { data } = useAuthStatus();
  return data?.authenticated ? data.user : null;
}

export function useLogin() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: LoginPayload) => api.auth.login(payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["auth"] }),
  });
}

export function useRegister() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: RegisterPayload) => api.auth.register(payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["auth"] }),
  });
}

export function useLogout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: api.auth.logout,
    onSettled: () => {
      queryClient.clear();
      window.location.href = "/login";
    },
  });
}

export function useConfig() {
  return useQuery({ queryKey: ["config"], queryFn: api.config, staleTime: 60_000 });
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Unexpected error";
}

export function errorCode(error: unknown): string {
  return error instanceof ApiError ? error.code : "internal_error";
}
