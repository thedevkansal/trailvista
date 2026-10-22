import React, { useState } from 'react';
import { Tag, X } from 'lucide-react';

const formatINR = (amount) => `₹${Number(amount).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`;

// Discount code entry for the booking card. The parent owns the applied
// coupon (it goes to create-order); this only collects and checks the code.
const CouponField = ({ applied, onApply, onRemove, disabled, idPrefix = 'coupon' }) => {
  const [code, setCode] = useState('');
  const [error, setError] = useState(null);
  const [checking, setChecking] = useState(false);

  if (applied) {
    return (
      <div className="flex items-center justify-between gap-3 rounded-xl border border-[#F2A65A]/30 bg-[#F2A65A]/10 px-4 py-3 text-sm">
        <span className="flex min-w-0 items-center gap-2 text-white">
          <Tag className="h-4 w-4 flex-shrink-0 text-[#F2A65A]" />
          <span className="truncate">
            <span className="font-semibold">{applied.code}</span>
            <span className="tv-num text-[#94A3B8]"> · {formatINR(applied.discount_amount)} off</span>
          </span>
        </span>
        <button
          type="button"
          onClick={onRemove}
          disabled={disabled}
          className="flex-shrink-0 rounded-full p-1 text-[#94A3B8] hover:text-white"
          aria-label={`Remove code ${applied.code}`}
        >
          <X className="h-4 w-4" />
        </button>
      </div>
    );
  }

  const submit = async (event) => {
    event.preventDefault();
    if (!code.trim()) return;
    setChecking(true);
    setError(null);
    try {
      await onApply(code.trim());
      setCode('');
    } catch (err) {
      setError(err.message || 'Could not apply this code.');
    } finally {
      setChecking(false);
    }
  };

  return (
    <form onSubmit={submit} noValidate>
      <label htmlFor={`${idPrefix}-code`} className="text-sm text-[#94A3B8]">
        Discount code
      </label>
      <div className="mt-2 flex gap-2">
        <input
          id={`${idPrefix}-code`}
          type="text"
          value={code}
          onChange={(e) => {
            setCode(e.target.value.toUpperCase());
            setError(null);
          }}
          maxLength={32}
          autoComplete="off"
          autoCapitalize="characters"
          spellCheck={false}
          placeholder="Enter code"
          aria-invalid={error ? 'true' : undefined}
          aria-describedby={error ? `${idPrefix}-error` : undefined}
          disabled={disabled || checking}
          className="h-11 min-w-0 flex-1 rounded-xl border border-white/10 bg-[#020617] px-4 text-[15px] uppercase text-white placeholder:normal-case placeholder:text-[#94A3B8]/60 hover:border-white/20 focus:border-[#F2A65A] focus:outline-none disabled:opacity-60"
          data-testid={`${idPrefix}-input`}
        />
        <button
          type="submit"
          disabled={disabled || checking || !code.trim()}
          className="tv-btn-ghost h-11 px-5 text-sm"
          data-testid={`${idPrefix}-apply`}
        >
          {checking ? 'Checking…' : 'Apply'}
        </button>
      </div>
      {error && (
        <p id={`${idPrefix}-error`} className="mt-2 text-sm text-red-400" role="alert">
          {error}
        </p>
      )}
    </form>
  );
};

export default CouponField;
