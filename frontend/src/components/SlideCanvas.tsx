import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/cn";
import type { Slide, SlideElement } from "@/types";

const BASE_W = 960;
const BASE_H = 540;

interface Palette {
  background: string;
  surface: string;
  text: string;
  muted: string;
  accent: string;
  accentSoft: string;
  titleFont: string;
  bodyFont: string;
}

const PALETTES: Record<string, Palette> = {
  academic_classic: {
    background: "#ffffff",
    surface: "#f4f1ea",
    text: "#1f2933",
    muted: "#5b6770",
    accent: "#7b2d26",
    accentSoft: "#eadfd6",
    titleFont: "Georgia, 'Noto Naskh Arabic', serif",
    bodyFont: "Calibri, 'Segoe UI', 'Noto Naskh Arabic', sans-serif",
  },
  modern_minimal: {
    background: "#ffffff",
    surface: "#f6f7f9",
    text: "#111827",
    muted: "#6b7280",
    accent: "#1d4ed8",
    accentSoft: "#e8eefc",
    titleFont: "'Segoe UI Semibold', 'Segoe UI', 'Noto Naskh Arabic', sans-serif",
    bodyFont: "'Segoe UI', 'Noto Naskh Arabic', sans-serif",
  },
  scientific_visual: {
    background: "#0f172a",
    surface: "#182236",
    text: "#f8fafc",
    muted: "#b6c2d2",
    accent: "#38bdf8",
    accentSoft: "#1e3a5f",
    titleFont: "'Segoe UI Semibold', 'Segoe UI', 'Noto Naskh Arabic', sans-serif",
    bodyFont: "'Segoe UI', 'Noto Naskh Arabic', sans-serif",
  },
};

function elementStyle(element: SlideElement): React.CSSProperties {
  return {
    position: "absolute",
    left: `${element.x}%`,
    top: `${element.y}%`,
    width: `${element.w}%`,
    height: element.h ? `${element.h}%` : "auto",
    textAlign: element.align === "center" ? "center" : element.align === "end" ? "right" : "left",
  };
}

function ElementBody({ element, palette, heading, large }: { element: SlideElement; palette: Palette; heading: boolean; large?: boolean }) {
  if (element.type === "bullets") {
    return (
      <ul style={{ margin: 0, paddingInlineStart: 26, fontFamily: palette.bodyFont, fontSize: 23, lineHeight: 1.4, color: palette.text }}>
        {element.items.map((item, index) => (
          <li key={index} style={{ marginBottom: 10 }}>
            {item}
          </li>
        ))}
      </ul>
    );
  }

  if (element.type === "table" && element.table) {
    return (
      <table style={{ width: "100%", borderCollapse: "collapse", fontFamily: palette.bodyFont, fontSize: 17, color: palette.text }}>
        <thead>
          <tr>
            {element.table.headers.map((header, index) => (
              <th
                key={index}
                style={{
                  background: palette.accent,
                  color: "#ffffff",
                  padding: "6px 8px",
                  border: `1px solid ${palette.accentSoft}`,
                  textAlign: "start",
                }}
              >
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {element.table.rows.map((row, rowIndex) => (
            <tr key={rowIndex}>
              {row.map((cell, cellIndex) => (
                <td
                  key={cellIndex}
                  style={{ padding: "6px 8px", border: `1px solid ${palette.accentSoft}`, textAlign: "start" }}
                >
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    );
  }

  if (element.type === "image") {
    return element.image_url ? (
      <img src={element.image_url} alt={element.attribution} style={{ width: "100%", height: "100%", objectFit: "contain" }} />
    ) : (
      <div style={{ width: "100%", height: "100%", background: palette.surface }} />
    );
  }

  const isHeading = element.type === "heading" || heading;
  const size = isHeading ? (large ? 46 : 34) : element.type === "caption" ? 18 : 23;
  return (
    <p
      style={{
        margin: 0,
        fontFamily: isHeading ? palette.titleFont : palette.bodyFont,
        fontWeight: isHeading ? 700 : 400,
        fontSize: size,
        lineHeight: 1.3,
        color: isHeading ? palette.text : element.type === "caption" ? palette.muted : palette.text,
        fontStyle: element.type === "quote" ? "italic" : "normal",
      }}
    >
      {element.text}
    </p>
  );
}

export function SlideCanvas({
  slide,
  theme = "academic_classic",
  language = "ar",
  className,
}: {
  slide: Slide;
  theme?: string;
  language?: "ar" | "en";
  className?: string;
}) {
  const palette = PALETTES[theme] ?? PALETTES.academic_classic;
  const wrapper = useRef<HTMLDivElement>(null);
  const [scale, setScale] = useState(1);
  const isHero = slide.layout === "title" || slide.layout === "section";
  const rtl = language === "ar";
  const sourcePages = [...new Set(slide.sources.map((source) => source.page_number))].sort((a, b) => a - b);

  useEffect(() => {
    const node = wrapper.current;
    if (!node) return;
    const observer = new ResizeObserver((entries) => {
      const width = entries[0]?.contentRect.width ?? BASE_W;
      setScale(width / BASE_W);
    });
    observer.observe(node);
    setScale(node.clientWidth / BASE_W);
    return () => observer.disconnect();
  }, []);

  return (
    <div
      ref={wrapper}
      dir={rtl ? "rtl" : "ltr"}
      className={cn("relative w-full overflow-hidden rounded-md border border-line", className)}
      style={{ aspectRatio: "16 / 9", background: palette.background }}
    >
      <div
        style={{
          width: BASE_W,
          height: BASE_H,
          transform: `scale(${scale})`,
          transformOrigin: "top left",
          position: "absolute",
          inset: 0,
        }}
      >
        {isHero ? (
          <>
            <div style={{ position: "absolute", zIndex: 1, left: 0, top: "12%", width: "4%", height: "76%", background: palette.accent }} />
            {slide.layout === "title" ? (
              <div style={{ position: "absolute", zIndex: 0, inset: 0, background: palette.surface, height: "55%", bottom: "auto" }} />
            ) : null}
          </>
        ) : (
          <div style={{ position: "absolute", left: 0, top: 0, width: "100%", height: 6, background: palette.accent }} />
        )}

        {!isHero && slide.title ? (
          <div
            style={{
              position: "absolute",
              left: "6%",
              top: "6%",
              width: "88%",
              fontFamily: palette.titleFont,
              fontWeight: 700,
              fontSize: 32,
              lineHeight: 1.25,
              color: palette.text,
              textAlign: rtl ? "right" : "left",
            }}
          >
            {slide.title}
          </div>
        ) : null}

        {slide.elements.map((element) => {
          if (!isHero && element.type === "heading" && element.text === slide.title) return null;
          const headingLike = element.type === "heading";
          return (
            <div key={element.id} style={elementStyle(element)}>
              <ElementBody element={element} palette={palette} heading={headingLike} large={isHero && headingLike} />
            </div>
          );
        })}

        {sourcePages.length ? (
          <div
            style={{
              position: "absolute",
              left: "6%",
              top: "92%",
              width: "88%",
              fontFamily: palette.bodyFont,
              fontSize: 13,
              color: palette.muted,
              textAlign: rtl ? "right" : "left",
            }}
          >
            {rtl ? "المصدر: ص " : "Source: p. "}
            {sourcePages.join(", ")}
          </div>
        ) : null}
      </div>
    </div>
  );
}
