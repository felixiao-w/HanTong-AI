"use client";

import Link, { type LinkProps } from "next/link";
import { useRouter } from "next/navigation";
import {
  type AnchorHTMLAttributes,
  type MouseEvent as ReactMouseEvent,
  type ReactNode,
  useCallback,
  useMemo,
} from "react";
import { startNavigation } from "@/lib/progress";
import { triggerPageMorph } from "@/lib/route-morph";

function resolveHrefString(href: LinkProps["href"]): string {
  if (typeof href === "string") {
    return href;
  }
  const pathname = href.pathname || "";
  if (typeof href.search === "string" && href.search) {
    const normalizedSearch = href.search.startsWith("?")
      ? href.search
      : `?${href.search}`;
    return `${pathname}${normalizedSearch}`;
  }
  if (href.query && typeof href.query === "object") {
    const params = new URLSearchParams();
    for (const [key, val] of Object.entries(href.query)) {
      if (val === undefined || val === null) {
        continue;
      }
      if (Array.isArray(val)) {
        val.forEach((item) => params.append(key, String(item)));
      } else {
        params.set(key, String(val));
      }
    }
    const qs = params.toString();
    return qs ? `${pathname}?${qs}` : pathname;
  }
  return pathname;
}

function isCrossPathname(hrefStr: string): boolean {
  if (
    typeof window === "undefined" ||
    !hrefStr ||
    hrefStr.startsWith("#") ||
    hrefStr.startsWith("mailto:") ||
    hrefStr.startsWith("tel:")
  ) {
    return false;
  }

  let parsedUrl: URL;
  try {
    parsedUrl = new URL(hrefStr, window.location.href);
  } catch {
    return false;
  }

  return (
    parsedUrl.origin === window.location.origin &&
    parsedUrl.pathname !== window.location.pathname
  );
}

function shouldNavigate(hrefStr: string): boolean {
  if (
    typeof window === "undefined" ||
    !hrefStr ||
    hrefStr.startsWith("#") ||
    hrefStr.startsWith("mailto:") ||
    hrefStr.startsWith("tel:")
  ) {
    return false;
  }

  let parsedUrl: URL;
  try {
    parsedUrl = new URL(hrefStr, window.location.href);
  } catch {
    return false;
  }

  if (parsedUrl.origin !== window.location.origin) {
    return false;
  }

  const hasSearchChange = parsedUrl.search !== window.location.search;
  return parsedUrl.pathname !== window.location.pathname || hasSearchChange;
}

function extractOriginPoint(
  source?: ReactMouseEvent<HTMLElement> | HTMLElement | null
): { x: number; y: number } | undefined {
  if (!source) {
    return undefined;
  }
  if ("clientX" in source) {
    if (source.clientX > 0 || source.clientY > 0) {
      return { x: source.clientX, y: source.clientY };
    }
    const rect = source.currentTarget?.getBoundingClientRect?.();
    if (rect && (rect.width > 0 || rect.height > 0)) {
      return {
        x: rect.left + rect.width / 2,
        y: rect.top + rect.height / 2,
      };
    }
    return undefined;
  }
  if (typeof source.getBoundingClientRect === "function") {
    const rect = source.getBoundingClientRect();
    if (rect.width > 0 || rect.height > 0) {
      return {
        x: rect.left + rect.width / 2,
        y: rect.top + rect.height / 2,
      };
    }
  }
  return undefined;
}

export function useMorphRouter() {
  const router = useRouter();

  const push = useCallback(
    (
      href: string,
      originSource?: ReactMouseEvent<HTMLElement> | HTMLElement | null
    ) => {
      if (typeof window !== "undefined" && !shouldNavigate(href)) {
        return;
      }
      if (isCrossPathname(href)) {
        triggerPageMorph(
          href,
          () => router.push(href),
          extractOriginPoint(originSource)
        );
        return;
      }
      startNavigation();
      router.push(href);
    },
    [router]
  );

  const replace = useCallback(
    (
      href: string,
      originSource?: ReactMouseEvent<HTMLElement> | HTMLElement | null
    ) => {
      if (typeof window !== "undefined" && !shouldNavigate(href)) {
        return;
      }
      if (isCrossPathname(href)) {
        triggerPageMorph(
          href,
          () => router.replace(href),
          extractOriginPoint(originSource)
        );
        return;
      }
      startNavigation();
      router.replace(href);
    },
    [router]
  );

  return useMemo(() => ({ push, replace }), [push, replace]);
}

export type TransitionLinkProps = LinkProps &
  Omit<AnchorHTMLAttributes<HTMLAnchorElement>, keyof LinkProps> & {
    children: ReactNode;
    replace?: boolean;
  };

export function TransitionLink({
  href,
  replace = false,
  prefetch = true,
  onClick,
  children,
  ...rest
}: TransitionLinkProps) {
  const router = useRouter();

  const handleClick = (e: ReactMouseEvent<HTMLAnchorElement>) => {
    onClick?.(e);

    if (
      e.defaultPrevented ||
      e.button !== 0 ||
      e.metaKey ||
      e.ctrlKey ||
      e.shiftKey ||
      e.altKey ||
      rest.target === "_blank" ||
      rest.download
    ) {
      return;
    }

    const hrefStr = resolveHrefString(href);
    if (isCrossPathname(hrefStr)) {
      e.preventDefault();
      triggerPageMorph(
        hrefStr,
        () => {
          if (replace) {
            router.replace(hrefStr);
          } else {
            router.push(hrefStr);
          }
        },
        extractOriginPoint(e)
      );
    }
  };

  return (
    <Link
      href={href}
      replace={replace}
      prefetch={prefetch}
      onClick={handleClick}
      data-transition-link="true"
      {...rest}
    >
      {children}
    </Link>
  );
}
