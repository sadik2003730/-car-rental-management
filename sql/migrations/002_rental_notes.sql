-- DDL-02. The administrator service owns authorization, ledger, audit and transaction.
ALTER TABLE rental.rentals ADD COLUMN internal_notes text;
