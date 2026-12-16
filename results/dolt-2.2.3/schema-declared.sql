claim_evidence @ working
CREATE TABLE `claim_evidence` (
  `claim_id` varchar(64) NOT NULL,
  `evidence_id` varchar(64) NOT NULL,
  `role` text,
  PRIMARY KEY (`claim_id`,`evidence_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

claims @ working
CREATE TABLE `claims` (
  `claim_id` varchar(64) NOT NULL,
  `jurisdiction` text,
  `question` text,
  `value` text,
  `value_state` text,
  `effective_date` text,
  `verified_date` text,
  `status` text,
  `supersedes` text,
  `note` text,
  PRIMARY KEY (`claim_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

evidence @ working
CREATE TABLE `evidence` (
  `evidence_id` varchar(64) NOT NULL,
  `source_title` text,
  `locator` text,
  `quoted_text` text,
  `retrieved_date` text,
  PRIMARY KEY (`evidence_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

