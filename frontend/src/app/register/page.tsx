"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";
import {
  ArrowRightIcon,
  BrandSeal,
  EyeIcon,
  EyeOffIcon,
} from "@/components/Icons";
import { ApiError, getMe, registerUser } from "@/lib/api";
import { clearToken, hasToken, setToken } from "@/lib/auth";

export default function RegisterPage() {
  const router = useRouter();
  const [name, setName] = useState<string>("");
  const [email, setEmail] = useState<string>("");
  const [password, setPassword] = useState<string>("");
  const [showPassword, setShowPassword] = useState<boolean>(false);
  const [errorMsg, setErrorMsg] = useState<string>("");
  const [isSubmitting, setIsSubmitting] = useState<boolean>(false);
  const [isCheckingAuth, setIsCheckingAuth] = useState<boolean>(true);

  useEffect(() => {
    let active = true;
    if (!hasToken()) {
      setIsCheckingAuth(false);
      return;
    }

    getMe()
      .then(() => {
        if (active) {
          router.replace("/studio");
        }
      })
      .catch(() => {
        clearToken();
        if (active) {
          setIsCheckingAuth(false);
        }
      });

    return () => {
      active = false;
    };
  }, [router]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setErrorMsg("");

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
      setToken(res.access_token);
      router.replace("/studio");
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorMsg(err.message);
      } else {
        setErrorMsg("Terjadi kesalahan saat mendaftarkan akun.");
      }
    } finally {
      setIsSubmitting(false);
    }
  }

  if (isCheckingAuth) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#FAFAF8] px-4">
        <div className="w-full max-w-md space-y-4 rounded-2xl border border-stone-200 bg-white p-8 shadow-sm">
          <div className="mx-auto h-10 w-36 animate-pulse rounded-lg bg-stone-100" />
          <div className="h-10 animate-pulse rounded-xl bg-stone-100" />
          <div className="h-10 animate-pulse rounded-xl bg-stone-100" />
          <div className="h-10 animate-pulse rounded-xl bg-stone-100" />
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-[#FAFAF8] px-4 py-10">
      <Link
        href="/"
        className="mb-6 flex items-center gap-2.5 rounded-xl px-2 py-1 transition hover:opacity-85"
      >
        <BrandSeal size="md" />
        <div>
          <p className="text-base font-bold tracking-tight text-zinc-900">
            HanTong AI
          </p>
          <p className="text-[11px] text-stone-500">
            Interactive Mandarin &amp; Decision Studio
          </p>
        </div>
      </Link>

      <div className="w-full max-w-md rounded-2xl border border-stone-200/90 bg-white p-6 shadow-sm sm:p-8">
        <div className="mb-6">
          <h1 className="text-xl font-bold tracking-tight text-zinc-900">
            Buat Akun Baru
          </h1>
          <p className="mt-1 text-xs text-stone-500">
            Simpan seluruh progres HSK, kata lemah, dan akses 6 modul studio
            interaktif secara terproteksi.
          </p>
        </div>

        {errorMsg && (
          <div
            role="alert"
            className="mb-4 rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs leading-relaxed text-red-800"
          >
            {errorMsg}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4" noValidate>
          <div>
            <label
              htmlFor="register-name"
              className="mb-1.5 block text-xs font-semibold text-zinc-800"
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
              disabled={isSubmitting}
              className="w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2.5 text-sm text-zinc-900 outline-none transition placeholder:text-stone-400 focus:border-[#B91C1C] focus:ring-2 focus:ring-red-100 disabled:bg-stone-50"
            />
          </div>

          <div>
            <label
              htmlFor="register-email"
              className="mb-1.5 block text-xs font-semibold text-zinc-800"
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
              disabled={isSubmitting}
              className="w-full rounded-xl border border-stone-300 bg-white px-3.5 py-2.5 text-sm text-zinc-900 outline-none transition placeholder:text-stone-400 focus:border-[#B91C1C] focus:ring-2 focus:ring-red-100 disabled:bg-stone-50"
            />
          </div>

          <div>
            <label
              htmlFor="register-password"
              className="mb-1.5 block text-xs font-semibold text-zinc-800"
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
                disabled={isSubmitting}
                className="w-full rounded-xl border border-stone-300 bg-white py-2.5 pr-10 pl-3.5 text-sm text-zinc-900 outline-none transition placeholder:text-stone-400 focus:border-[#B91C1C] focus:ring-2 focus:ring-red-100 disabled:bg-stone-50"
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                className="absolute inset-y-0 right-0 flex items-center px-3 text-stone-400 hover:text-zinc-700"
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
            <p className="mt-1 text-[11px] text-stone-400">
              Gunakan minimal 8 karakter.
            </p>
          </div>

          <button
            type="submit"
            disabled={isSubmitting}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-[#B91C1C] px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-red-800 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <span>{isSubmitting ? "Mendaftarkan..." : "Daftar & Masuk"}</span>
            {!isSubmitting && <ArrowRightIcon className="h-4 w-4" />}
          </button>
        </form>

        <p className="mt-6 text-center text-xs text-stone-500">
          Sudah punya akun?{" "}
          <Link
            href="/login"
            className="font-semibold text-[#B91C1C] hover:underline"
          >
            Masuk di sini
          </Link>
        </p>
      </div>
    </div>
  );
}
