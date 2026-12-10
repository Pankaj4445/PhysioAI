import { create } from "zustand";
import type { User } from "../types";

type Auth = {
  token: string | null;
  user: User | null;
  initialized: boolean;
  setToken: (token: string | null) => void;
  setUser: (user: User | null) => void;
  finish: () => void;
};

export const useAuth = create<Auth>((set) => ({
  token: null,
  user: null,
  initialized: false,
  setToken: (token) => set({ token }),
  setUser: (user) => set({ user }),
  finish: () => set({ initialized: true }),
}));
