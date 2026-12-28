import Image from "next/image";

export function Brand() {
  return (
    <p className="flex items-center gap-2.5 text-lg font-semibold tracking-tight">
      <Image src="/icon-192.png" alt="" width={32} height={32} unoptimized />
      HowSure
    </p>
  );
}
