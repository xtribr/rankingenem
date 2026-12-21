#!/usr/bin/env bash
# Executar na raiz do backend. Apenas DDL do ensaio local.
set -eu
sed -nE '/^CREATE TABLE IF NOT EXISTS "public"\."school_skills" /,/^\);/p;
      /^CREATE SEQUENCE IF NOT EXISTS "public"\."school_skills_id_seq"/,/;/p;
      /^ALTER SEQUENCE .*"school_skills_id_seq" OWNED/p;
      /^ALTER TABLE ONLY "public"\."school_skills" ALTER COLUMN/p;
      /^ALTER TABLE ONLY "public"\."school_skills"$/,+1p;
      /^CREATE INDEX "idx_school_skills_/p;
      /^ALTER TABLE "public"\."school_skills" ENABLE/p;
      /^CREATE POLICY "school_skills_select"/p' supabase/baseline_producao.sql
