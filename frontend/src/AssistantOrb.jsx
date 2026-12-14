import React, { useEffect, useRef } from 'react';

// Orb artwork supplied with the Lakshmi Assistant design.
export function AssistantOrb({ state, amplitude }) {
  const canvasRef = useRef(null);
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let rafId;
    let t = 0;
    let smoothAmp = 0.14;

    const sparks = Array.from({ length: 18 }, (_, i) => ({
      angle: (i / 18) * Math.PI * 2,
      distFactor: 0.42 + (i % 4) * 0.13,
      speed: 0.011 + (i % 3) * 0.005,
      radius: 1.2 + (i % 3) * 0.65,
      phase: i * 0.85,
    }));

    const palettes = {
      idle: {
        core: ["#FFFBEB", "#F59E0B", "#B45309"],
        ribbons: [
          "rgba(253, 224, 71, 0.56)",
          "rgba(245, 158, 11, 0.48)",
          "rgba(217, 119, 6, 0.38)",
          "rgba(255, 248, 220, 0.35)",
        ],
        halo: "rgba(251, 191, 36, 0.45)",
        ring: "rgba(253, 230, 138, 0.55)",
        spark: "rgba(255, 251, 235, 0.92)",
      },
      speaking: {
        core: ["#FFFDF2", "#FBBF24", "#D97706"],
        ribbons: [
          "rgba(253, 224, 71, 0.74)",
          "rgba(245, 158, 11, 0.64)",
          "rgba(234, 88, 12, 0.46)",
          "rgba(255, 255, 255, 0.42)",
        ],
        halo: "rgba(251, 191, 36, 0.68)",
        ring: "rgba(254, 240, 138, 0.70)",
        spark: "rgba(254, 249, 195, 0.98)",
      },
      listening: {
        core: ["#ECFDF5", "#16A34A", "#065F46"],
        ribbons: [
          "rgba(52, 211, 153, 0.64)",
          "rgba(22, 163, 74, 0.54)",
          "rgba(167, 243, 208, 0.45)",
          "rgba(255, 255, 255, 0.30)",
        ],
        halo: "rgba(52, 211, 153, 0.52)",
        ring: "rgba(167, 243, 208, 0.62)",
        spark: "rgba(209, 250, 229, 0.95)",
      },
      waiting: {
        core: ["#FEFCE8", "#FACC15", "#B45309"],
        ribbons: [
          "rgba(250, 204, 21, 0.68)",
          "rgba(245, 158, 11, 0.56)",
          "rgba(253, 224, 71, 0.50)",
          "rgba(255, 255, 255, 0.36)",
        ],
        halo: "rgba(250, 204, 21, 0.58)",
        ring: "rgba(254, 240, 138, 0.90)",
        spark: "rgba(254, 249, 195, 0.95)",
      },
      blocked: {
        core: ["#FFF7ED", "#D97706", "#92400E"],
        ribbons: [
          "rgba(251, 146, 60, 0.66)",
          "rgba(217, 119, 6, 0.55)",
          "rgba(180, 83, 9, 0.45)",
          "rgba(255, 237, 213, 0.32)",
        ],
        halo: "rgba(217, 119, 6, 0.54)",
        ring: "rgba(253, 186, 116, 0.92)",
        spark: "rgba(254, 215, 170, 0.92)",
      },
      completed: {
        core: ["#F0FDF4", "#15803D", "#14532D"],
        ribbons: [
          "rgba(74, 222, 128, 0.65)",
          "rgba(21, 128, 61, 0.55)",
          "rgba(134, 239, 172, 0.46)",
          "rgba(255, 255, 255, 0.34)",
        ],
        halo: "rgba(74, 222, 128, 0.54)",
        ring: "rgba(187, 247, 208, 0.72)",
        spark: "rgba(220, 252, 231, 0.95)",
      },
      recall: {
        core: ["#FEF2F2", "#DC2626", "#7F1D1D"],
        ribbons: [
          "rgba(248, 113, 113, 0.74)",
          "rgba(220, 38, 38, 0.64)",
          "rgba(185, 28, 28, 0.54)",
          "rgba(254, 202, 202, 0.34)",
        ],
        halo: "rgba(220, 38, 38, 0.68)",
        ring: "rgba(254, 202, 202, 0.85)",
        spark: "rgba(254, 226, 226, 0.96)",
      },
    };

    const render = () => {
      const st = state;
      const targetAmp =
        st === "speaking"
          ? 0.22 + amplitude.current * 0.78
          : st === "listening"
          ? 0.12 + amplitude.current * 0.65 + Math.sin(t * 1.1) * 0.06
          : st === "waiting"
          ? 0.18 + Math.sin(t * 1.8) * 0.12
          : st === "recall"
          ? 0.25 + Math.sin(t * 2.2) * 0.14
          : 0.10;

      smoothAmp += (targetAmp - smoothAmp) * 0.16;
      t += st === "speaking" ? 0.066 : st === "blocked" ? 0.012 : 0.030;

      const dpr = Math.min(2, window.devicePixelRatio || 1);
      const size = 148;
      if (canvas.width !== size * dpr) {
        canvas.width = size * dpr;
        canvas.height = size * dpr;
      }

      ctx.save();
      ctx.scale(dpr, dpr);
      ctx.clearRect(0, 0, size, size);

      const cx = size / 2;
      const cy = size / 2;
      const pal = palettes[st] || palettes.idle;

      const haloGrad = ctx.createRadialGradient(cx, cy, 12, cx, cy, 72);
      haloGrad.addColorStop(0, pal.halo);
      haloGrad.addColorStop(0.65, pal.halo.replace(/[\d.]+\)$/, "0.14)"));
      haloGrad.addColorStop(1, "rgba(0, 0, 0, 0)");
      ctx.fillStyle = haloGrad;
      ctx.beginPath();
      ctx.arc(cx, cy, 72, 0, Math.PI * 2);
      ctx.fill();

      ctx.save();
      ctx.strokeStyle = pal.ring;
      ctx.lineWidth = 1.1;
      ctx.setLineDash([3, 4]);
      ctx.beginPath();
      ctx.arc(cx, cy, 46 + smoothAmp * 6, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();

      if (st === "speaking") {
        const r1 = 42 + smoothAmp * 16;
        const r2 = 50 + smoothAmp * 20;
        ctx.strokeStyle = "rgba(254, 240, 138, 0.45)";
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.arc(cx, cy, r1, 0, Math.PI * 2);
        ctx.stroke();

        ctx.strokeStyle = "rgba(254, 240, 138, 0.24)";
        ctx.beginPath();
        ctx.arc(cx, cy, r2, 0, Math.PI * 2);
        ctx.stroke();
      } else if (st === "waiting") {
        const pulseR = 50 + Math.sin(t * 2.2) * 6;
        ctx.strokeStyle = "rgba(253, 224, 71, 0.92)";
        ctx.lineWidth = 2.8;
        ctx.beginPath();
        ctx.arc(cx, cy, pulseR, 0, Math.PI * 2);
        ctx.stroke();
      } else if (st === "blocked") {
        ctx.strokeStyle = "rgba(251, 146, 60, 0.94)";
        ctx.lineWidth = 2.8;
        ctx.setLineDash([7, 4]);
        ctx.beginPath();
        ctx.arc(cx, cy, 52, 0, Math.PI * 2);
        ctx.stroke();
        ctx.setLineDash([]);
      } else if (st === "completed") {
        ctx.strokeStyle = "rgba(187, 247, 208, 0.82)";
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.arc(cx, cy, 51, 0, Math.PI * 2);
        ctx.stroke();
      } else if (st === "recall") {
        const p1 = (t * 0.5) % 1;
        const p2 = (t * 0.5 + 0.5) % 1;
        [p1, p2].forEach((p) => {
          ctx.strokeStyle = `rgba(254, 202, 202, ${(1 - p) * 0.92})`;
          ctx.lineWidth = 2.6;
          ctx.beginPath();
          ctx.arc(cx, cy, 38 + p * 32, 0, Math.PI * 2);
          ctx.stroke();
        });
      }

      pal.ribbons.forEach((ribbonColor, idx) => {
        ctx.fillStyle = ribbonColor;
        ctx.beginPath();
        const baseR = 34 + idx * 2.1 + smoothAmp * 7.5;
        const lobes = 4 + idx;
        const rot = t * (idx % 2 === 0 ? 1.05 : -0.88) + idx * 1.15;

        for (let a = 0; a <= Math.PI * 2 + 0.08; a += 0.065) {
          const wave =
            Math.sin(a * lobes + rot) * (3.4 + smoothAmp * 8.5) +
            Math.cos(a * (lobes - 1) - rot * 1.4) * (2.0 + smoothAmp * 4.5);
          const r = baseR + wave;
          const x = cx + Math.cos(a) * r;
          const y = cy + Math.sin(a) * r;
          if (a === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.closePath();
        ctx.fill();
      });

      const coreR = 32 + smoothAmp * 4.2;
      const coreGrad = ctx.createRadialGradient(cx - 9, cy - 11, 3, cx, cy, coreR);
      coreGrad.addColorStop(0, pal.core[0]);
      coreGrad.addColorStop(0.55, pal.core[1]);
      coreGrad.addColorStop(1, pal.core[2]);

      ctx.fillStyle = coreGrad;
      ctx.beginPath();
      ctx.arc(cx, cy, coreR, 0, Math.PI * 2);
      ctx.fill();

      ctx.strokeStyle = "rgba(255, 248, 220, 0.72)";
      ctx.lineWidth = 1.4;
      ctx.stroke();

      sparks.forEach((sp) => {
        sp.angle += sp.speed * (st === "speaking" ? 2.0 : 0.85);
        const orbit = coreR * sp.distFactor + (st === "speaking" ? smoothAmp * 14 : 0);
        const sx = cx + Math.cos(sp.angle) * orbit;
        const sy = cy + Math.sin(sp.angle) * orbit;
        const alpha = 0.4 + Math.abs(Math.sin(t * 2 + sp.phase)) * 0.6;

        ctx.fillStyle = pal.spark.replace(/[\d.]+\)$/, `${alpha})`);
        ctx.beginPath();
        ctx.arc(sx, sy, sp.radius, 0, Math.PI * 2);
        ctx.fill();
      });

      const gloss = ctx.createLinearGradient(cx, cy - coreR, cx, cy);
      gloss.addColorStop(0, "rgba(255, 255, 255, 0.75)");
      gloss.addColorStop(1, "rgba(255, 255, 255, 0)");
      ctx.fillStyle = gloss;
      ctx.beginPath();
      ctx.ellipse(cx, cy - coreR * 0.46, coreR * 0.6, coreR * 0.26, 0, 0, Math.PI * 2);
      ctx.fill();

      ctx.restore();
      if (!reduceMotion) rafId = requestAnimationFrame(render);
    };

    render();
    return () => cancelAnimationFrame(rafId);
  }, [state, amplitude]);

  return (
    <canvas
      ref={canvasRef}
      className="orb-canvas"
      aria-hidden="true"
    />
  );
}
