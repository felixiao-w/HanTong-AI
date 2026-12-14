import type { Transition, Variants } from "framer-motion";

export const SIDEBAR_SPRING = {
  type: "spring" as const,
  stiffness: 320,
  damping: 32,
  mass: 0.9,
} satisfies Transition;

export const PILL_SPRING = {
  type: "spring" as const,
  stiffness: 420,
  damping: 32,
} satisfies Transition;

export const CARD_SPRING = {
  type: "spring" as const,
  stiffness: 300,
  damping: 28,
} satisfies Transition;

export const MODULE_TRANSITION = {
  duration: 0.28,
  ease: [0.22, 1, 0.36, 1] as const,
} satisfies Transition;

export const moduleDirectionalVariants: Variants = {
  enter: (direction: number = 1) => ({
    opacity: 0,
    y: direction > 0 ? 16 : -16,
    scale: 0.992,
  }),
  center: {
    opacity: 1,
    y: 0,
    scale: 1,
    transition: {
      duration: 0.24,
      ease: [0.22, 1, 0.36, 1],
    },
  },
  exit: (direction: number = 1) => ({
    opacity: 0,
    y: direction > 0 ? -12 : 12,
    scale: 0.994,
    transition: {
      duration: 0.16,
      ease: [0.22, 1, 0.36, 1],
    },
  }),
};

export const phaseVariants: Variants = {
  enter: {
    opacity: 0,
    y: 12,
  },
  center: {
    opacity: 1,
    y: 0,
    transition: MODULE_TRANSITION,
  },
  exit: {
    opacity: 0,
    y: -10,
    transition: {
      duration: 0.18,
      ease: [0.22, 1, 0.36, 1],
    },
  },
};

export const questionSlideVariants: Variants = {
  enter: (direction: number = 1) => ({
    opacity: 0,
    x: direction >= 0 ? 26 : -26,
    scale: 0.99,
  }),
  center: {
    opacity: 1,
    x: 0,
    scale: 1,
    transition: MODULE_TRANSITION,
  },
  exit: (direction: number = 1) => ({
    opacity: 0,
    x: direction >= 0 ? -24 : 24,
    scale: 0.99,
    transition: {
      duration: 0.18,
      ease: [0.22, 1, 0.36, 1],
    },
  }),
};

export const stageManagerVariants: Variants = {
  enter: {
    opacity: 0,
    y: 12,
    scale: 0.992,
  },
  center: {
    opacity: 1,
    y: 0,
    scale: 1,
    transition: {
      duration: 0.22,
      ease: [0.22, 1, 0.36, 1],
    },
  },
  exit: {
    opacity: 0,
    y: -6,
    scale: 0.995,
    transition: {
      duration: 0.09,
      ease: [0.4, 0, 1, 1],
    },
  },
};

export const staggerContainerVariants: Variants = {
  hidden: {},
  visible: {
    transition: {
      staggerChildren: 0.055,
    },
  },
};

export const staggerItemVariants: Variants = {
  hidden: {
    opacity: 0,
    y: 12,
  },
  visible: {
    opacity: 1,
    y: 0,
    transition: MODULE_TRANSITION,
  },
};

export const resultContainerVariants: Variants = {
  hidden: {},
  visible: {
    transition: {
      staggerChildren: 0.045,
    },
  },
};

export const resultUnfoldVariants: Variants = {
  hidden: {
    opacity: 0,
    y: 12,
    scale: 0.985,
  },
  visible: {
    opacity: 1,
    y: 0,
    scale: 1,
    transition: {
      duration: 0.26,
      ease: [0.22, 1, 0.36, 1],
    },
  },
};
