import Image from "next/image";

/** A picture that covers its box (the box must be positioned). Decorative, so no alt text. */
export function Cover({
  src,
  sizes,
  priority = false,
  className = "",
}: {
  src: string;
  sizes: string;
  priority?: boolean;
  className?: string;
}) {
  return (
    <Image
      src={src}
      alt=""
      fill
      sizes={sizes}
      priority={priority}
      className={`object-cover ${className}`}
    />
  );
}

/** A writer's Steam avatar, or their first letter when they have none. */
export function Avatar({ src, name, size = 28 }: { src: string | null; name: string; size?: number }) {
  if (!src) {
    return (
      <span
        aria-hidden
        style={{ width: size, height: size, fontSize: size * 0.45 }}
        className="inline-flex shrink-0 items-center justify-center rounded-full bg-raised font-bold text-muted"
      >
        {name.slice(0, 1).toUpperCase()}
      </span>
    );
  }
  return (
    <Image
      src={src}
      alt=""
      width={size}
      height={size}
      className="shrink-0 rounded-full ring-1 ring-line"
    />
  );
}
