claim_evidence @ working
CREATE TABLE `claim_evidence` (
  `claim_id` varchar(200) NOT NULL,
  `evidence_id` varchar(200) NOT NULL,
  `role` varchar(200),
  PRIMARY KEY (`claim_id`,`evidence_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

claims @ working
CREATE TABLE `claims` (
  `claim_id` varchar(200) NOT NULL,
  `jurisdiction` varchar(200),
  `question` varchar(200),
  `value` varchar(200),
  `value_state` varchar(200),
  `effective_date` date,
  `verified_date` date,
  `status` varchar(200),
  `supersedes` varchar(200),
  `note` varchar(200),
  PRIMARY KEY (`claim_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

evidence @ working
CREATE TABLE `evidence` (
  `evidence_id` varchar(200) NOT NULL,
  `source_title` varchar(200),
  `locator` varchar(200),
  `quoted_text` varchar(200),
  `retrieved_date` date,
  PRIMARY KEY (`evidence_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_bin;

