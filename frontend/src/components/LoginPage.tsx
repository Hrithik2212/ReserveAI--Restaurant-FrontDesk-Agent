import React, { useEffect, useRef, useState } from 'react';
import { ArrowRight, ArrowLeft, ShieldCheck } from 'lucide-react';
import { loginGuest } from '../api/client';
import { AuthUser } from '../types/chat';
import { BrandLogo } from './BrandLogo';

const SEEDED_GUESTS = [
  { name: 'Aarav', digits: '9845011111', note: 'Indiranagar · 650 pts' },
  { name: 'Divya', digits: '9845066666', note: 'Support demo' },
  { name: 'Vikram', digits: '9845055555', note: 'Formal tone' },
];

type LoginPageProps = {
  onSuccess: (user: AuthUser) => void;
};

export const LoginPage: React.FC<LoginPageProps> = ({ onSuccess }) => {
  const [step, setStep] = useState<'phone' | 'otp' | 'name'>('phone');
  const [digits, setDigits] = useState('9845011111');
  const [otp, setOtp] = useState<string[]>(['', '', '', '', '', '']);
  const [guestName, setGuestName] = useState('');
  const [resendTimer, setResendTimer] = useState(28);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const otpRefs = useRef<(HTMLInputElement | null)[]>([]);
  const nameInputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    if (step !== 'otp') return;
    otpRefs.current[0]?.focus();
    setResendTimer(28);
    const id = window.setInterval(() => {
      setResendTimer((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => window.clearInterval(id);
  }, [step]);

  useEffect(() => {
    if (step === 'name') {
      nameInputRef.current?.focus();
    }
  }, [step]);

  const cleanDigits = digits.replace(/\D/g, '').slice(0, 10);
  const formattedPhone =
    cleanDigits.length > 5
      ? `+91 ${cleanDigits.slice(0, 5)} ${cleanDigits.slice(5)}`
      : `+91 ${cleanDigits}`;

  const handlePhoneSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (cleanDigits.length < 10) return;
    setStep('otp');
  };

  const handleOtpChange = (index: number, value: string) => {
    const num = value.replace(/\D/g, '').slice(-1);
    const next = [...otp];
    next[index] = num;
    setOtp(next);
    if (num && index < 5) {
      otpRefs.current[index + 1]?.focus();
    }
  };

  const handleOtpKeyDown = (index: number, e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Backspace' && !otp[index] && index > 0) {
      otpRefs.current[index - 1]?.focus();
    }
  };

  const handleOtpPaste = (e: React.ClipboardEvent<HTMLInputElement>) => {
    const pasted = e.clipboardData.getData('text').replace(/\D/g, '').slice(0, 6);
    if (!pasted) return;
    e.preventDefault();
    const next = ['', '', '', '', '', ''];
    for (let i = 0; i < pasted.length; i++) next[i] = pasted[i];
    setOtp(next);
    otpRefs.current[Math.min(pasted.length, 5)]?.focus();
  };

  const handleVerify = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await loginGuest(`+91${cleanDigits}`);
      if (res.needsName) {
        setGuestName('');
        setStep('name');
        return;
      }
      if (!res.user) {
        throw new Error('Unable to sign in right now.');
      }
      onSuccess(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to sign in right now.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleNameSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = guestName.trim();
    if (!trimmed) return;
    setError(null);
    setSubmitting(true);
    try {
      const res = await loginGuest(`+91${cleanDigits}`, trimmed);
      if (!res.user) {
        throw new Error('Unable to finish signing you in right now.');
      }
      onSuccess(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to finish signing you in right now.');
    } finally {
      setSubmitting(false);
    }
  };

  const fillDemoOtp = () => {
    setOtp(['2', '0', '1', '6', '8', '4']);
  };

  return (
    <div className="min-h-screen bg-dough flex flex-col lg:flex-row">
      {/* Left editorial photo panel (desktop) */}
      <div className="hidden lg:flex lg:w-[46%] relative overflow-hidden bg-oven-dark">
        <img
          src="/assets/brikoven/gallery/home_08_dsc03168_1.jpg"
          alt="GoodFoods Hearth wood-fired sourdough kitchen"
          className="absolute inset-0 w-full h-full object-cover opacity-80"
        />
        <div className="absolute inset-0 bg-gradient-to-t from-oven-dark/90 via-oven-dark/35 to-oven-dark/20" />

        <div className="relative z-10 flex flex-col justify-between p-12 text-white w-full">
          <div className="flex items-center gap-3">
            <img
              src="/assets/brikoven/brand/icon_stamp.png"
              alt="GoodFoods Hearth stamp"
              className="w-10 h-10 rounded-full bg-white/95 p-1 object-contain"
            />
            <span className="font-display text-xs tracking-[0.14em] uppercase text-white/90">
              Bengaluru · Est. 2016
            </span>
          </div>

          <div className="max-w-md space-y-4">
            <p className="font-serif text-3xl leading-snug text-white">
              “Choose an outlet, a date and a time. We’ll keep a seat warm.”
            </p>
            <p className="text-sm leading-relaxed text-white/75">
              Wood-fired sourdough fermented for 72 hours, in-house mozzarella every morning, and a
              personal front desk that remembers your table.
            </p>
            <div className="pt-2 flex items-center gap-6 text-[11px] font-display uppercase tracking-[0.12em] text-white/70">
              <span>14 Ovens</span>
              <span className="w-1 h-1 rounded-full bg-white/40" />
              <span>Embers Circle</span>
              <span className="w-1 h-1 rounded-full bg-white/40" />
              <span>Church Street</span>
            </div>
          </div>
        </div>
      </div>

      {/* Right clean light OTP login surface */}
      <div className="flex-1 flex flex-col justify-between p-6 sm:p-10 lg:p-14 bg-dough">
        <div className="flex items-center justify-between">
          <BrandLogo size="md" />
          <span className="text-[11px] font-display uppercase tracking-[0.12em] text-muted bg-surface-alt px-3 py-1 rounded-full">
            Front Desk
          </span>
        </div>

        <div className="w-full max-w-sm mx-auto my-12 animate-pop-in">
          <div className="mb-8 space-y-2">
            <h1 className="font-serif text-[28px] leading-tight text-charcoal">
              {step === 'phone'
                ? 'Sign in with your number'
                : step === 'otp'
                  ? 'Enter verification code'
                  : 'What should we call you?'}
            </h1>
            <p className="text-sm text-muted leading-relaxed">
              {step === 'phone'
                ? 'We’ll pull up your past visits, dietary notes, and active table holds.'
                : step === 'otp'
                  ? `We sent a 6-digit code to ${formattedPhone}.`
                  : 'We’ll use this to welcome you at the desk and personalize your bookings.'}
            </p>
          </div>

          {step === 'phone' ? (
            <form onSubmit={handlePhoneSubmit} className="space-y-4">
              <label className="block space-y-1.5">
                <span className="text-[11px] font-display uppercase tracking-[0.1em] text-muted">
                  Mobile number
                </span>
                <div className="flex items-center gap-2 bg-white border border-charcoal/12 rounded-2xl px-4 py-3 shadow-card focus-within:border-brick focus-within:ring-2 focus-within:ring-brick/15 transition">
                  <span className="text-sm font-medium text-charcoal select-none pr-2 border-r border-charcoal/10">
                    +91
                  </span>
                  <input
                    type="tel"
                    inputMode="numeric"
                    value={cleanDigits}
                    onChange={(e) => setDigits(e.target.value)}
                    placeholder="98459 82915"
                    className="w-full bg-transparent outline-none text-[15px] text-charcoal placeholder:text-muted/50 tracking-wide"
                  />
                </div>
              </label>

              <button
                type="submit"
                disabled={cleanDigits.length < 10}
                className="w-full flex items-center justify-center gap-2 rounded-2xl bg-brick hover:bg-brick-bg disabled:opacity-40 text-white text-sm font-medium py-3.5 px-5 transition shadow-card"
              >
                Send OTP
                <ArrowRight className="w-4 h-4" />
              </button>

              <div className="flex items-center gap-2 text-xs text-muted pt-1">
                <ShieldCheck className="w-4 h-4 text-brick shrink-0" />
                <span>Demo login — enter any 10 digits or pick a seeded guest below.</span>
              </div>

              <div className="pt-2 flex flex-wrap gap-1.5">
                {SEEDED_GUESTS.map((g) => (
                  <button
                    key={g.digits}
                    type="button"
                    onClick={() => {
                      setDigits(g.digits);
                      setError(null);
                    }}
                    className={`px-2.5 py-1.5 rounded-xl border text-[11px] transition ${
                      cleanDigits === g.digits
                        ? 'bg-surface-user border-user-border text-brick font-medium'
                        : 'bg-white border-charcoal/10 text-muted hover:text-charcoal hover:border-charcoal/20'
                    }`}
                  >
                    {g.name} · <span className="opacity-75">{g.note}</span>
                  </button>
                ))}
              </div>
            </form>
          ) : step === 'otp' ? (
            <form onSubmit={handleVerify} className="space-y-5">
              <div className="flex items-center justify-between gap-2">
                {otp.map((digit, idx) => (
                  <input
                    key={idx}
                    ref={(el) => {
                      otpRefs.current[idx] = el;
                    }}
                    type="text"
                    inputMode="numeric"
                    maxLength={1}
                    value={digit}
                    onChange={(e) => handleOtpChange(idx, e.target.value)}
                    onKeyDown={(e) => handleOtpKeyDown(idx, e)}
                    onPaste={handleOtpPaste}
                    aria-label={`OTP digit ${idx + 1}`}
                    className="w-12 h-14 text-center text-lg font-semibold rounded-2xl bg-white border border-charcoal/12 text-charcoal shadow-card focus:outline-none focus:border-brick focus:ring-2 focus:ring-brick/15 transition"
                  />
                ))}
              </div>

              {error && (
                <p className="text-xs text-brick bg-surface-user border border-user-border rounded-xl px-3 py-2">
                  {error}
                </p>
              )}

              <button
                type="submit"
                disabled={submitting}
                className="w-full flex items-center justify-center gap-2 rounded-2xl bg-brick hover:bg-brick-bg disabled:opacity-50 text-white text-sm font-medium py-3.5 px-5 transition shadow-card"
              >
                {submitting ? 'Signing in…' : 'Verify & enter chat'}
                {!submitting && <ArrowRight className="w-4 h-4" />}
              </button>

              <div className="flex items-center justify-between text-xs text-muted pt-1">
                <button
                  type="button"
                  onClick={() => setStep('phone')}
                  className="inline-flex items-center gap-1 hover:text-charcoal transition"
                >
                  <ArrowLeft className="w-3.5 h-3.5" />
                  Change number
                </button>
                <div className="flex items-center gap-3">
                  <button
                    type="button"
                    onClick={fillDemoOtp}
                    className="text-brick hover:underline font-medium"
                  >
                    Fill demo code
                  </button>
                  <span className="text-muted/75">
                    {resendTimer > 0
                      ? `Resend 00:${String(resendTimer).padStart(2, '0')}`
                      : 'Resend OTP'}
                  </span>
                </div>
              </div>
            </form>
          ) : (
            <form onSubmit={handleNameSubmit} className="space-y-4">
              <label className="block space-y-1.5">
                <span className="text-[11px] font-display uppercase tracking-[0.1em] text-muted">
                  Your name
                </span>
                <div className="flex items-center bg-white border border-charcoal/12 rounded-2xl px-4 py-3 shadow-card focus-within:border-brick focus-within:ring-2 focus-within:ring-brick/15 transition">
                  <input
                    ref={nameInputRef}
                    type="text"
                    maxLength={60}
                    required
                    value={guestName}
                    onChange={(e) => setGuestName(e.target.value)}
                    placeholder="e.g., Ananya"
                    aria-label="Your name"
                    className="w-full bg-transparent outline-none text-[15px] text-charcoal placeholder:text-muted/50"
                  />
                </div>
              </label>

              {error && (
                <p className="text-xs text-brick bg-surface-user border border-user-border rounded-xl px-3 py-2">
                  {error}
                </p>
              )}

              <button
                type="submit"
                disabled={submitting || !guestName.trim()}
                className="w-full flex items-center justify-center gap-2 rounded-2xl bg-brick hover:bg-brick-bg disabled:opacity-40 text-white text-sm font-medium py-3.5 px-5 transition shadow-card"
              >
                {submitting ? 'Saving…' : 'Continue to chat'}
                {!submitting && <ArrowRight className="w-4 h-4" />}
              </button>

              <div className="flex items-center justify-between text-xs text-muted pt-1">
                <button
                  type="button"
                  onClick={() => {
                    setError(null);
                    setStep('phone');
                  }}
                  className="inline-flex items-center gap-1 hover:text-charcoal transition"
                >
                  <ArrowLeft className="w-3.5 h-3.5" />
                  Change number
                </button>
              </div>
            </form>
          )}
        </div>

        <div className="flex items-center justify-between text-xs text-muted/80">
          <span>Wood-fired sourdough. Since 2016.</span>
          <span className="hidden sm:inline">Bengaluru · 14 outlets</span>
        </div>
      </div>
    </div>
  );
};
