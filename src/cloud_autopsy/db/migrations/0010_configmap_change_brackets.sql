-- CA-P2-007c R2 (decision D13; provisional, synthetic-only development environment): contract profile 5,
-- which pins observation kinds 0.5 (an optional collector-clock ``observed`` bracket on ``configmap_change``)
-- with acquisition batch 0.3, unchanged. Forward-only and additive. Migrations 0001-0009, ca.contract_pin,
-- the acquisition-batch version constraint and every stored row are unchanged.
--
-- Observation kinds 0.5 becomes additionally supported, so a plan may pin profile 5 (checked by the 0006 plan
-- trigger against ca.contract_pin and this table). Stored evidence is never re-labelled: a record carries the
-- earliest kind registry version under which it is valid, so every stored 0.1-0.4 record keeps its label,
-- identity and content digest, and only a configmap_change carrying ``observed`` is labelled 0.5.

INSERT INTO ca.contract_version_supported (contract_name, contract_version) VALUES
  ('observation-kinds', 'ca-observation-kinds/0.5-provisional');
