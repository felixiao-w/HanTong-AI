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
import { ApiError, getMe, registerUser } from "@/lib/api";
import { clearCachedUser, setCachedUser } from "@/lib/auth";
import { staggerContainerVariants, staggerItemVariants } from "@/lib/motion";

export default function RegisterPage() {
  const morphRouter = useMorphRouter();
  const [name, setName] = useState<string>("");
  const [email, setEmail] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [showPassword, setShowPassword] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [isSuccess, setIsSuccess] = useState<boolean>(false);

  useEffect(() => {
    let active = true;

    getMe({ silent: true })
      .then((user) => {
        if (active) {
          setCachedUser(user);
          morphRouter.replace("/studio");
        }
      })
      .catch(() => {
        clearCachedUser();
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

    const trimmedName = name.trim();
    const trimmedEmail = email.trim();

    if (trimmedName.length < 2) {
      setErrorMsg("Nama lengkap minimal 2 karakter.");
      return;
    }
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      setErrorMsg("Masukkan alamat email yang valid.");
      return;
    }
    if (!password.trim() || password.length < 8) {
      setErrorMsg("Password minimal 8 karakter dan tidak boleh hanya spasi.");
      return;
    }

    setIsSubmitting(true);
    try {
      const res = await registerUser({
        name: trimmedName,
        email: trimmedEmail,
        password,
      });
      setCachedUser(res.user);
      setIsSuccess(true);
      morphRouter.replace("/studio", formEl);
    } catch (err) {
      setIsSuccess(false);
      if (err instanceof ApiError) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg("Terjadi kesalahan saat mendaftarkan akun.");
      }
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <AuthShell
      mode="register"
      heading="Buat Akun Baru"
      subheading="Simpan progres HSK, daftar kata lemah, dan akses 6 modul studio secara terproteksi."
    >
      <AnimatePresence mode="wait">
        {errorMsg && (
          <motion.div
            key="register-error"
            role="alert"
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.18 }}
            className="mb-5 rounded-2xl border border-[var(--danger-border)] bg-[var(--danger-bg)] px-4 py-3 text-sm leading-relaxed text-[var(--danger-text)]"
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
            htmlFor="register-name"
            className="mb-2 block text-sm font-semibold text-[var(--text-primary)]"
          >
            Nama Lengkap
          </label>
          <input
            id="register-name"
            type="text"
            autoComplete="name"
            required
            minLength={2}
            maxLength={80}
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Contoh: Budi Santoso"
            disabled={isSubmitting || isSuccess}
            className="studio-input h-11 px-4 text-[15px]"
          />
        </motion.div>

        <motion.div variants={staggerItemVariants}>
          <label
            htmlFor="register-email"
            className="mb-2 block text-sm font-semibold text-[var(--text-primary)]"
          >
            Email
          </label>
          <input
            id="register-email"
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="nama@email.com"
            disabled={isSubmitting || isSuccess}
            className="studio-input h-11 px-4 text-[15px]"
          />
        </motion.div>

        <motion.div variants={staggerItemVariants}>
          <label
            htmlFor="register-password"
            className="mb-2 block text-sm font-semibold text-[var(--text-primary)]"
          >
            Password
          </label>
          <div className="relative">
            <input
              id="register-password"
              type={showPassword ? "text" : "password"}
              autoComplete="new-password"
              required
              minLength={8}
              maxLength={128}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Minimal 8 karakter"
              disabled={isSubmitting || isSuccess}
              className="studio-input h-11 pr-11 pl-4 text-[15px]"
            />
            <button
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              className="absolute inset-y-0 right-0 flex items-center rounded-r-[14px] px-3.5 text-[var(--text-muted)] transition-colors hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(var(--mod-rgb),0.45)]"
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
          <p className="mt-1.5 text-xs text-[var(--text-muted)]">
            Gunakan minimal 8 karakter.
          </p>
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
            Buat Akun
          </StatefulActionButton>
        </motion.div>
      </motion.form>

      <div className="mt-5 border-t border-[var(--border-soft)] pt-5">
        <p className="text-center text-sm text-[var(--text-secondary)]">
          Sudah punya akun?{" "}
          <TransitionLink
            href="/login"
            className="font-semibold text-[var(--accent)] hover:underline"
          >
            Masuk di sini
          </TransitionLink>
        </p>
      </div>
    </AuthShell>
  );
}
