import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Wallet, Eye, EyeOff, ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button.tsx";
import { Input } from "@/components/ui/input.tsx";
import { Label } from "@/components/ui/label.tsx";
import { toast } from "sonner";
import { useAuth } from "@/hooks/use-auth.ts";

export default function SignIn() {
  const navigate = useNavigate();
  const { signIn } = useAuth();
  const [show, setShow] = useState(false);
  const [loading, setLoading] = useState(false);
  const [form, setForm] = useState({ email: "", password: "" });

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.email || !form.password) {
      toast.error("Please enter your email and password");
      return;
    }
    setLoading(true);
    const success = await signIn(form.email, form.password);
    setLoading(false);
    if (success) {
      navigate("/");
    }
  };


  return (
    <div className="min-h-screen flex">
      {/* Left panel */}
      <div className="hidden lg:flex flex-col justify-between w-[480px] bg-[var(--color-sidebar)] p-10 shrink-0">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-[var(--color-sidebar-primary)] flex items-center justify-center">
            <Wallet size={20} className="text-white" />
          </div>
          <span className="text-white font-bold text-lg">FinanceOS</span>
        </div>
        <div>
          <p className="text-4xl font-bold text-white leading-tight mb-4">
            Your money,<br />fully in control.
          </p>
          <p className="text-[var(--color-sidebar-foreground)] opacity-60 text-sm">
            Track income, expenses, budgets, and get powerful financial insights — powered by Django, Supabase & PostgreSQL.
          </p>
        </div>
        <div className="grid grid-cols-2 gap-4">
          {[
            { label: "Architecture", value: "Django 5" },
            { label: "Database", value: "PostgreSQL" },
            { label: "Authentication", value: "Email & JWT" },
            { label: "Security", value: "Bcrypt & Audit" },
          ].map((s) => (
            <div key={s.label} className="bg-[var(--color-sidebar-accent)] rounded-xl p-4">
              <p className="text-white font-bold text-xl">{s.value}</p>
              <p className="text-[var(--color-sidebar-foreground)] opacity-60 text-xs mt-0.5">{s.label}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Right panel */}
      <div className="flex-1 flex items-center justify-center p-6">
        <div className="w-full max-w-[400px] space-y-6">
          {/* Mobile logo */}
          <div className="flex items-center gap-3 lg:hidden">
            <div className="w-9 h-9 rounded-xl bg-primary flex items-center justify-center">
              <Wallet size={18} className="text-primary-foreground" />
            </div>
            <span className="font-bold text-lg">FinanceOS</span>
          </div>

          <div>
            <h2 className="text-2xl font-bold">Welcome back</h2>
            <p className="text-muted-foreground text-sm mt-1">Use your email and password. Google sign-in and password recovery are temporarily unavailable.</p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="email">Email Address</Label>
              <Input
                id="email"
                type="email"
                placeholder="your.email@example.com"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
                required
              />
            </div>
            <div className="space-y-1.5">
              <div className="flex items-center justify-between">
                <Label htmlFor="password">Password</Label>
              </div>
              <div className="relative">
                <Input
                  id="password"
                  type={show ? "text" : "password"}
                  placeholder="••••••••"
                  value={form.password}
                  onChange={(e) => setForm({ ...form, password: e.target.value })}
                  className="pr-10"
                  required
                />
                <button
                  type="button"
                  onClick={() => setShow((v) => !v)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground cursor-pointer"
                >
                  {show ? <EyeOff size={16} /> : <Eye size={16} />}
                </button>
              </div>
            </div>
            <Button type="submit" className="w-full gap-2 cursor-pointer" disabled={loading}>
              {loading ? "Signing in…" : <><span>Sign In</span><ArrowRight size={16} /></>}
            </Button>
          </form>

          <p className="text-center text-sm text-muted-foreground">
            Don{"'"}t have an account?{" "}
            <Link to="/sign-up" className="text-primary font-medium hover:underline">Sign up free</Link>
          </p>
        </div>
      </div>
    </div>
  );
}
