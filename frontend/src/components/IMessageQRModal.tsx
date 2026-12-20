import React, { useState } from 'react';
import { QRCodeSVG } from 'qrcode.react';
import { X, Copy, Check, MessageCircle, Smartphone } from 'lucide-react';

type IMessageQRModalProps = {
  open: boolean;
  onClose: () => void;
};

const IMESSAGE_HANDLE = '+91 98459 82915';
const IMESSAGE_URI = 'sms:+919845982915&body=Hi%20GoodFoods%20Hearth%2C%20I%27d%20like%20to%20connect%20my%20front%20desk';

export const IMessageQRModal: React.FC<IMessageQRModalProps> = ({ open, onClose }) => {
  const [copied, setCopied] = useState(false);

  if (!open) return null;

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(IMESSAGE_HANDLE);
    } catch {
      // ignore clipboard errors in restricted contexts
    }
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-oven-dark/35 backdrop-blur-[2px]"
      onClick={onClose}
    >
      <div
        className="w-full max-w-sm bg-white rounded-3xl border border-charcoal/10 shadow-float overflow-hidden animate-pop-in"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-6 pt-5 pb-4 flex items-start justify-between border-b border-charcoal/6">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-surface-user border border-user-border flex items-center justify-center text-brick">
              <MessageCircle className="w-4 h-4" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-charcoal leading-tight">
                Connect on iMessage
              </h2>
              <p className="text-xs text-muted mt-0.5">GoodFoods Hearth Front Desk · Photon</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="p-1.5 rounded-full text-muted hover:text-charcoal hover:bg-surface-alt transition"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-6 flex flex-col items-center text-center space-y-5">
          <div className="p-4 bg-dough rounded-2xl border border-charcoal/10 shadow-card">
            <QRCodeSVG
              value={IMESSAGE_URI}
              size={188}
              bgColor="#FAFAFA"
              fgColor="#232323"
              level="M"
              imageSettings={{
                src: '/assets/brikoven/brand/icon_stamp.png',
                height: 36,
                width: 36,
                excavate: true,
              }}
            />
          </div>

          <div className="space-y-1.5 max-w-[260px]">
            <div className="inline-flex items-center gap-1.5 text-xs font-medium text-brick">
              <Smartphone className="w-3.5 h-3.5" />
              Scan with your iPhone camera
            </div>
            <p className="text-xs text-muted leading-relaxed">
              Opens your Messages app with GoodFoods Hearth ready to save as a contact for bookings,
              reminders, and quick host relays.
            </p>
          </div>

          <div className="w-full flex items-center justify-between gap-2 bg-surface-alt rounded-xl px-3.5 py-2.5 border border-charcoal/6">
            <span className="text-xs font-medium text-charcoal tracking-wide">
              {IMESSAGE_HANDLE}
            </span>
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1 text-xs font-medium text-brick hover:text-brick-bg transition"
            >
              {copied ? (
                <>
                  <Check className="w-3.5 h-3.5" />
                  Copied
                </>
              ) : (
                <>
                  <Copy className="w-3.5 h-3.5" />
                  Copy
                </>
              )}
            </button>
          </div>

          <button
            type="button"
            onClick={onClose}
            className="w-full rounded-xl bg-charcoal hover:bg-oven-dark text-white text-sm font-medium py-2.5 transition"
          >
            Continue on web chat
          </button>
        </div>
      </div>
    </div>
  );
};
