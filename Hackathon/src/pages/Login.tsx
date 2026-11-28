import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Eye,
  EyeOff,
  ArrowRight,
  Sparkles,
  CheckCircle2,
  ShieldAlert,
  Lock,
  Mail,
} from 'lucide-react';
import { Logo } from '../components/Logo';
import { useApp } from '../context/AppContext';

export const Login: React.FC = () => {
  const { loginDemo, pushToast } = useApp();
  const navigate = useNavigate();

  const [email, setEmail] = useState('alex.mercer@introvates.ai');
  const [password, setPassword] = useState('demo-introvates-2026');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [isSignUpMode, setIsSignUpMode] = useState(false);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim() || !password.trim()) {
      pushToast({
        type: 'warning',
        title: 'Missing credentials',
        description: 'Enter any email and password, or click Demo Login.',
      });
      return;
    }
    const namePart = email.split('@')[0].replace(/[._-]/g, ' ');
    const displayName =
      namePart
        .split(' ')
        .filter(Boolean)
        .map((w) => w[0].toUpperCase() + w.slice(1))
        .join(' ') || 'Alex Mercer';

    loginDemo(email.trim(), displayName);
    navigate('/dashboard');
  };

  const handleQuickDemoLogin = () => {
    loginDemo('alex.mercer@introvates.ai', 'Alex Mercer');
    navigate('/dashboard');
  };

  return (
    <div className="min-h-screen bg-[#8DB9F0] text-[#121C2D] grid lg:grid-cols-12 relative overflow-hidden">
      <div className="pointer-events-none fixed inset-0 bg-grid-subtle opacity-65" />

      {/* Left Column: 60% Powder Blue Branding & Animated Workflow */}
      <div className="lg:col-span-7 relative flex flex-col justify-between p-8 sm:p-12 lg:p-16 overflow-hidden border-b lg:border-b-0 lg:border-r border-[#275599]/15">
        {/* Abstract animated workflow visualization */}
        <svg
          className="pointer-events-none absolute inset-0 h-full w-full opacity-35"
          viewBox="0 0 800 600"
          fill="none"
          preserveAspectRatio="xMidYMid slice"
        >
          <motion.path
            d="M80 180 C 200 180, 220 300, 340 300 C 460 300, 480 160, 620 160 C 700 160, 740 240, 780 240"
            stroke="#275599"
            strokeWidth="2"
            strokeDasharray="8 6"
            animate={{ strokeDashoffset: [0, -56] }}
            transition={{ duration: 4, repeat: Infinity, ease: 'linear' }}
          />
          <motion.path
            d="M40 420 C 180 420, 240 300, 340 300 C 440 300, 500 440, 660 440 C 720 440, 760 380, 800 380"
            stroke="#D96D47"
            strokeWidth="2"
            strokeDasharray="6 6"
            animate={{ strokeDashoffset: [0, -48] }}
            transition={{ duration: 5, repeat: Infinity, ease: 'linear' }}
          />
          {[
            { cx: 140, cy: 192, r: 7, color: '#275599' },
            { cx: 340, cy: 300, r: 10, color: '#F5B69E' },
            { cx: 560, cy: 175, r: 7, color: '#275599' },
            { cx: 580, cy: 425, r: 6, color: '#D96D47' },
          ].map((node, i) => (
            <motion.circle
              key={i}
              cx={node.cx}
              cy={node.cy}
              r={node.r}
              fill={node.color}
              animate={{ scale: [1, 1.3, 1], opacity: [0.65, 1, 0.65] }}
              transition={{ duration: 2.8, delay: i * 0.5, repeat: Infinity }}
            />
          ))}
        </svg>

        <div className="relative z-10">
          <Logo size="lg" />
        </div>

        <motion.div
          initial={{ opacity: 0, y: 18 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45 }}
          className="relative z-10 my-10 lg:my-0 max-w-xl"
        >
          <span className="inline-flex items-center gap-2 rounded-full border border-[#275599]/20 bg-[#E9E8F8] px-3.5 py-1 text-xs font-semibold text-[#1E3F73] mb-5 shadow-sm">
            <Sparkles className="h-3.5 w-3.5 text-[#D96D47]" />
            AI-Powered Process Intelligence
          </span>

          <h1 className="text-3xl sm:text-4xl lg:text-5xl font-bold tracking-tight leading-[1.12] text-[#121C2D]">
            Understand your processes. Unlock your potential.
          </h1>

          <p className="mt-4 text-sm sm:text-base text-[#1E3354] font-medium leading-relaxed">
            Introvates AI automatically reconstructs operational workflows from raw enterprise event logs, uncovers hidden bottlenecks, classifies deviations, and simulates high-ROI process optimizations.
          </p>

          <div className="mt-8 space-y-3.5">
            {[
              'Discover hidden inefficiencies.',
              'Understand actual workflows.',
              'Optimize business performance.',
            ].map((benefit, idx) => (
              <div key={idx} className="flex items-center gap-3">
                <div className="flex h-6 w-6 items-center justify-center rounded-full bg-[#E9E8F8] border border-[#275599]/25 text-[#275599]">
                  <CheckCircle2 className="h-3.5 w-3.5" />
                </div>
                <span className="text-sm font-semibold text-[#121C2D]">{benefit}</span>
              </div>
            ))}
          </div>
        </motion.div>

        <div className="relative z-10 flex items-center justify-between text-xs font-medium text-[#1E3354] pt-4 border-t border-[#275599]/15">
          <span>Introvates AI • Hackathon Edition</span>
          <span>Problem Statement 3</span>
        </div>
      </div>

      {/* Right Column: 30% Soft Lavender White Login Card */}
      <div className="lg:col-span-5 relative z-10 flex items-center justify-center p-6 sm:p-10 lg:p-12 bg-[#D3E4FA]/65">
        <motion.div
          initial={{ opacity: 0, scale: 0.97 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.4 }}
          className="w-full max-w-md glass-card rounded-3xl p-7 sm:p-8 border border-[#275599]/20 shadow-soft-lg"
        >
          <div className="mb-6">
            <h2 className="text-2xl font-bold text-[#121C2D]">
              {isSignUpMode ? 'Create demo account' : 'Welcome back'}
            </h2>
            <p className="mt-1 text-xs sm:text-sm text-[#4A5973]">
              {isSignUpMode
                ? 'Start exploring process intelligence with local demo state.'
                : 'Sign in to access your Process Intelligence workspace.'}
            </p>
          </div>

          {/* Demo Auth Notice */}
          <div className="mb-5 rounded-xl border border-[#D96D47]/40 bg-[#F5B69E]/35 p-3 flex items-start gap-2.5">
            <ShieldAlert className="h-4 w-4 text-[#943F22] shrink-0 mt-0.5" />
            <p className="text-[11px] text-[#121C2D] leading-relaxed">
              <strong className="font-bold text-[#943F22]">Demo Authentication:</strong> Uses local browser state only. Not secure production authentication.
            </p>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-[#121C2D] mb-1.5">
                Email address
              </label>
              <div className="relative">
                <Mail className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#4A5973]" />
                <input
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@company.com"
                  className="w-full rounded-xl border border-[#275599]/20 bg-white/85 py-2.5 pl-10 pr-4 text-sm text-[#121C2D] placeholder-[#64748B] focus:border-[#275599] focus:outline-none focus:ring-2 focus:ring-[#8DB9F0]/60"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#121C2D] mb-1.5">
                Password
              </label>
              <div className="relative">
                <Lock className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[#4A5973]" />
                <input
                  type={showPassword ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter password"
                  className="w-full rounded-xl border border-[#275599]/20 bg-white/85 py-2.5 pl-10 pr-10 text-sm text-[#121C2D] placeholder-[#64748B] focus:border-[#275599] focus:outline-none focus:ring-2 focus:ring-[#8DB9F0]/60"
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((s) => !s)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-[#4A5973] hover:text-[#121C2D]"
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            <div className="flex items-center justify-between text-xs">
              <label className="inline-flex items-center gap-2 text-[#121C2D] font-medium cursor-pointer">
                <input
                  type="checkbox"
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                  className="h-4 w-4 rounded border-[#275599]/40 text-[#275599] focus:ring-[#8DB9F0]"
                />
                Remember me
              </label>
              <button
                type="button"
                onClick={() =>
                  pushToast({
                    type: 'info',
                    title: 'Demo Password Reset',
                    description: 'In demo mode, any non-empty email and password will sign you in.',
                  })
                }
                className="font-semibold text-[#275599] hover:underline"
              >
                Forgot password?
              </button>
            </div>

            <button
              type="submit"
              className="w-full flex items-center justify-center gap-2 rounded-xl bg-[#275599] py-2.5 px-4 text-sm font-semibold text-white shadow-soft hover:bg-[#1E3F73] transition-all"
            >
              <span>{isSignUpMode ? 'Create Demo Workspace' : 'Sign In'}</span>
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>

          <div className="my-5 flex items-center gap-3">
            <div className="h-px flex-1 bg-[#275599]/15" />
            <span className="text-[11px] uppercase tracking-wider font-semibold text-[#4A5973]">or</span>
            <div className="h-px flex-1 bg-[#275599]/15" />
          </div>

          <button
            type="button"
            onClick={handleQuickDemoLogin}
            className="w-full flex items-center justify-center gap-2 rounded-xl border border-[#D96D47]/40 bg-[#F5B69E] py-2.5 px-4 text-sm font-bold text-[#121C2D] shadow-peach hover:bg-[#EC9372] transition-colors"
          >
            <Sparkles className="h-4 w-4" />
            <span>Instant Demo Login (Alex Mercer)</span>
          </button>

          <p className="mt-6 text-center text-xs text-[#4A5973]">
            {isSignUpMode ? 'Already have a demo workspace?' : "Don't have an account?"}{' '}
            <button
              type="button"
              onClick={() => setIsSignUpMode((m) => !m)}
              className="font-bold text-[#275599] hover:underline transition-colors"
            >
              {isSignUpMode ? 'Sign in' : 'Sign up'}
            </button>
          </p>
        </motion.div>
      </div>
    </div>
  );
};
