"use client";

import { cn } from "@/lib/utils";
import { LucideIcon } from "lucide-react";

export interface TabDefinition {
  id: string;
  label: string;
  icon?: LucideIcon;
  badge?: string | number;
}

interface TabsProps {
  tabs: TabDefinition[];
  active: string;
  onChange: (id: string) => void;
  className?: string;
}

export function Tabs({ tabs, active, onChange, className }: TabsProps) {
  return (
    <div
      role="tablist"
      aria-label="Seções da escola"
      className={cn(
        "flex overflow-x-auto border-b border-slate-200 gap-2",
        className
      )}
    >
      {tabs.map((tab,index) => {
        const isActive = tab.id === active;
        const Icon = tab.icon;
        return (
          <button
            key={tab.id}
            role="tab"
            aria-selected={isActive}
            aria-controls={`panel-${tab.id}`}
            id={`tab-${tab.id}`}
            tabIndex={isActive ? 0 : -1}
            onKeyDown={event => {
              const next = {ArrowRight:index+1, ArrowLeft:index-1, Home:0, End:tabs.length-1}[event.key];
              if (next == null) return;
              event.preventDefault();
              const id = tabs[(next+tabs.length)%tabs.length].id;
              onChange(id);
              document.getElementById(`tab-${id}`)?.focus();
            }}
            onClick={event => {onChange(tab.id);event.currentTarget.scrollIntoView({block:'nearest',inline:'nearest'});}}
            className={cn(
              "group flex min-h-12 items-center gap-2 whitespace-nowrap border-b-[3px] px-3 text-sm font-semibold focus-visible:outline-offset-[-3px]",
              isActive ? "border-sky-600 text-sky-800" : "border-transparent text-slate-600 hover:text-sky-900"
            )}
          >
            {Icon && (
              <Icon
                className={cn(
                  "h-4 w-4 transition-colors",
                  isActive ? "text-[#139ED3]" : "text-slate-400 group-hover:text-slate-600"
                )}
              />
            )}
            <span>{tab.label}</span>
            {tab.badge != null && (
              <span
                className={cn(
                  "ml-0.5 inline-flex items-center justify-center rounded-full px-2 py-0.5 text-xs font-semibold",
                  isActive ? "bg-sky-100 text-sky-700" : "bg-slate-200 text-slate-600"
                )}
              >
                {tab.badge}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}

interface TabPanelProps {
  id: string;
  active: string;
  children: React.ReactNode;
}

export function TabPanel({ id, active, children }: TabPanelProps) {
  if (id !== active) return null;
  return (
    <div
      role="tabpanel"
      id={`panel-${id}`}
      aria-labelledby={`tab-${id}`}
      className="focus:outline-none"
    >
      {children}
    </div>
  );
}
