import React from 'react';

type DateSeparatorProps = {
  label: string;
};

export const DateSeparator: React.FC<DateSeparatorProps> = ({ label }) => (
  <div className="flex justify-center my-5">
    <span className="inline-flex items-center px-3 py-1 rounded-full bg-white border border-charcoal/8 shadow-card text-[11px] font-medium text-muted tracking-wide">
      {label}
    </span>
  </div>
);
