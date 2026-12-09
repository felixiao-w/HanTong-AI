"use client";

import { AnimatePresence, motion } from "framer-motion";
import { FormEvent, useEffect, useState } from "react";
import { AuthShell } from "@/components/auth/AuthShell";
import { ArrowRightIcon, EyeIcon, EyeOffIcon } from "@/components/Icons";
import { StatefulActionButton } from "@/components/ui/stateful-action-button";
import {
  TransitionLink,
  useMorphRouter,
} from "@/components/ui/transition-link";
import { ApiError, getMe, loginUser } from "@/lib/api";
import { clearToken, hasToken, setToken } from "@/lib/auth";
import { staggerContainerVariants, staggerItemVariants } from "@/lib/motion";

export default function LoginPage() {
  const morphRouter = useMorphRouter();
  const [email, setEmail] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [showPassword, setShowPassword] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [isSuccess, setIsSuccess] = useState<boolean>(false);

  useEffect(() => {
    let active = true;
    if (!hasToken()) {
      return;
    }

    getMe({ silent: true })
      .then(() => {
        if (active) {
          morphRouter.replace("/studio");
        }
      })
      .catch(() => {
        clearToken();
      });

    return () => {
      active = false;
    };
  }, [morphRouter]);

  async function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const formEl = e.currentTarget;
    setErrorMsg("");
    setIsSuccess(false);

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !password) {
      setErrorMsg("Email dan password wajib diisi.");
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await loginUser({ email: trimmedEmail, password });
      setToken(res.access_token);
      setIsSuccess(true);
      morphRouter.replace("/studio", formEl);
    } catch (err) {
      setIsSuccess(false);
      if (err instanceof ApiError) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg("Terjadi kesalahan saat menghubungi server.");
      }
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <AuthShell
      mode="login"
      heading="Masuk ke Studio"
      subheading="Akses 6 modul belajar Mandarin dan pengambilan keputusan terstruktur."
    >
      <AnimatePresence mode="wait">
        {errorMsg && (
          <motion.div
            key="login-error"
            role="alert"
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.18 }}
            className="mb-5 rounded-xl border border-[var(--danger-border)] bg-[var(--danger-bg)] px-4 py-3 text-sm leading-relaxed text-[var(--danger-text)]"
          >
            {errorMsg}
          </motion.div>
        )}
      </AnimatePresence>

      <motion.form
        variants={staggerContainerVariants}
        initial="hidden"
        animate="visible"
        onSubmit={handleSubmit}
        className="space-y-4"
        noValidate
      >
        <motion.div variants={staggerItemVariants}>
          <label
            htmlFor="login-email"
            className="mb-2 block text-sm font-semibold text-[var(--text-primary)]"
          >
            Email
          </label>
          <input
            id="login-email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="nama@email.com"
            disabled={isSubmitting || isSuccess}
            className="studio-input h-12 px-4 text-[15px]"
          />
        </motion.div>

        <motion.div variants={staggerItemVariants}>
          <label
            htmlFor="login-password"
            className="mb-2 block text-sm font-semibold text-[var(--text-primary)]"
          >
            Password
          </label>
          <div className="relative">
            <input
              id="login-password"
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Masukkan password"
              disabled={isSubmitting || isSuccess}
              className="studio-input h-12 pr-11 pl-4 text-[15px]"
            />
            <button
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              className="absolute inset-y-0 right-0 flex items-center px-3.5 text-[var(--text-muted)] transition-colors hover:text-[var(--text-primary)]"
              aria-label={
                showPassword ? "Sembunyikan password" : "Tampilkan password"
              }
            >
              {showPassword ? (
                <EyeOffIcon className="h-4 w-4" />
              ) : (
                <EyeIcon className="h-4 w-4" />
              )}
            </button>
          </div>
        </motion.div>

        <motion.div variants={staggerItemVariants} className="pt-1">
          <StatefulActionButton
            type="submit"
            variant="primary"
            size="lg"
            fullWidth
            disabled={isSubmitting || isSuccess}
            isLoading={isSubmitting}
            isSuccess={isSuccess}
            loadingText="Memverifikasi..."
            successText="Berhasil"
            icon={<ArrowRightIcon className="h-4 w-4" />}
          >
            Masuk
          </StatefulActionButton>
        </motion.div>
      </motion.form>

      <div className="mt-5 flex flex-col items-center gap-3.5 border-t border-[var(--border-soft)] pt-5">
        <button
          type="button"
          disabled={isSubmitting || isSuccess}
          onClick={() => {
            setEmail("demo@hantong.ai");
            setPassword("hantong123");
            setErrorMsg("");
          }}
          className="inline-flex h-9 items-center gap-2 rounded-xl border border-[var(--border-soft)] bg-[var(--bg-subtle)]/80 px-4 text-xs font-medium text-[var(--text-secondary)] transition-colors hover:border-[var(--accent)] hover:text-[var(--accent)] disabled:opacity-50"
        >
          <span className="h-1.5 w-1.5 rounded-full bg-[var(--accent)]" />
          <span>
            Gunakan Akun Demo &middot;{" "}
            <span className="font-mono-nums font-semibold text-[var(--text-primary)]">
              demo@hantong.ai
            </span>
          </span>
        </button>

        <p className="text-center text-sm text-[var(--text-secondary)]">
          Belum punya akun?{" "}
          <TransitionLink
            href="/register"
            className="font-semibold text-[var(--accent)] hover:underline"
          >
            Daftar gratis di sini
          </TransitionLink>
        </p>
      </div>
    </AuthShell>
  );
}
