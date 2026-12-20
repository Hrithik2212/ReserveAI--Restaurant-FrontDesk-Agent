import React from 'react';

type BrandLogoProps = {
  size?: 'sm' | 'md' | 'lg';
  showStamp?: boolean;
  className?: string;
};

export const BrandLogo: React.FC<BrandLogoProps> = ({
  size = 'md',
  showStamp = false,
  className = '',
}) => {
  const textSize =
    size === 'lg'
      ? 'text-2xl sm:text-[26px] tracking-[0.06em]'
      : size === 'sm'
        ? 'text-sm tracking-[0.08em]'
        : 'text-lg tracking-[0.07em]';

  return (
    <span className={`inline-flex items-center gap-2 select-none ${className}`}>
      {showStamp && (
        <img
          src="/assets/brikoven/brand/icon_stamp.png"
          alt=""
          className={size === 'lg' ? 'w-7 h-7 object-contain' : 'w-5 h-5 object-contain'}
        />
      )}
      <span className={`font-display font-bold uppercase text-charcoal leading-none ${textSize}`}>
        GoodFoods <span className="text-brick">Hearth</span>
      </span>
    </span>
  );
};
