--SCHEMA DDL:

--optimize it yet with indexes, CHECK constraints, audit triggers, etc.

--Create Database
CREATE DATABASE Reminders;

--Create LoanApplications
CREATE TABLE LoanApplication (
    LoanApplicationId int IDENTITY(1,1) PRIMARY KEY,
    AccountNumber nvarchar(50) NOT NULL,
    LoanNumber nvarchar(50) NOT NULL,
    ApplicationNumber nvarchar(50) NOT NULL,
	CurrentPaymentAmount decimal(18,2) NOT NULL,
	LoanDescription nvarchar(500) NULL,
	OpenDate date NULL,
    AddedDate datetime2 NOT NULL
		CONSTRAINT DF_LoanApplication_AddedDate DEFAULT SYSUTCDATETIME(),
    UpdatedDate datetime2 NULL,
	CONSTRAINT UQ_LoanApplication_Account_Loan_Application UNIQUE (AccountNumber, LoanNumber, ApplicationNumber)
);


--Create Contact
CREATE TABLE Contact (
    ContactId int IDENTITY(1,1) PRIMARY KEY,
	MainName varchar(500) NULL,
	CoBorrowerName varchar(500) NULL,
    Email nvarchar(320) NULL,
    Mobile nvarchar(15) NULL,
	AddedDate datetime2 NOT NULL
		CONSTRAINT DF_Contact_AddedDate DEFAULT SYSUTCDATETIME()
);

--Create ApplicationContact
CREATE TABLE ApplicationContact (
	ApplicationContactId int IDENTITY(1,1) PRIMARY KEY,
    LoanApplicationId int NOT NULL,
    ContactId int NOT NULL,
	TextingOptStatus tinyint NOT NULL
		CONSTRAINT DF_ApplicationContact_IsOptedToTexting DEFAULT 0
		CHECK (TextingOptStatus IN (0,1,2)), --(0,1,2) => (not opted to be texted, opted in, opted out of texting)
    PreferredMethodOfContact VARCHAR(10) NOT NULL
		CHECK (CK_ApplicationContact_PreferredMethodOfContact  IN (PreferredMethodOfContact]='Email' OR [PreferredMethodOfContact]='Text' OR [PreferredMethodOfContact]='Phone')),  --0,1,2 (Phone, text, email)
    EffectiveFrom datetime2 NOT NULL,
	EffectiveTo datetime2 NULL,
	CONSTRAINT CK_ApplicationContact_EffectiveDates CHECK (EffectiveTo IS NULL OR EffectiveTo > EffectiveFrom),
	FOREIGN KEY (LoanApplicationId) REFERENCES LoanApplication(LoanApplicationId),
	FOREIGN KEY (ContactId) REFERENCES Contact(ContactId)
);

--Create Template
CREATE TABLE Template (
    TemplateId int PRIMARY KEY,
    Body nvarchar(MAX) NOT NULL,
	Subject nvarchar(MAX) NULL
);


INSERT INTO Template
(
    TemplateId,
    Body,
    Subject
)
VALUES
(
    1,
    'Hi <SALUTATION>, this is a reminder that your <DESCRIPTION> loan payment of <PAYMENT AMOUNT> is due on <DUE DATE>. Please make your payment by the due date to keep your account up to date.',
    'Upcoming Loan Payment'
),
(
    2,
    'Hi <SALUTATION>, this is a reminder that your <DESCRIPTION> loan payment of <PAYMENT AMOUNT> is due tomorrow. Please make your payment by the due date to keep your account up to date.',
    'Loan Payment Due Tomorrow'
),
(
    3,
    'Hi <SALUTATION>, our records show that your <DESCRIPTION> loan payment of <PAYMENT AMOUNT> is past due. Please contact us if you have any questions or need assistance.',
    'Past Due Loan Payment'
);

--Create Reminder
CREATE TABLE Reminder (
    ReminderId int IDENTITY(1,1) PRIMARY KEY,
    ApplicationContactId int NOT NULL,
    PaymentAmount decimal(18,2) NOT NULL,
    TemplateId int NOT NULL,
    DueDate date NOT NULL,
	RecipientEmail nvarchar(320),
	RecipientMobile nvarchar(15),
	Body nvarchar(MAX) NOT NULL,
    FOREIGN KEY (ApplicationContactId) REFERENCES ApplicationContact(ApplicationContactId),
	FOREIGN KEY (TemplateId) REFERENCES Template(TemplateId)
);

ALTER TABLE Reminder
ADD ContactMethodUsed VARCHAR(10) NOT NULL
    CONSTRAINT CK_Reminder_ContactMethodUsed
    CHECK (ContactMethodUsed IN ('Email', 'Text')); --since phone, will default to either text/email

ALTER TABLE Reminder
ADD CONSTRAINT CK_Reminder_Recipient
CHECK
(
    (ContactMethodUsed = 'Text' --text
        AND RecipientEmail IS NULL
        AND RecipientMobile IS NOT NULL)
    OR
    (ContactMethodUsed = 'Email'
        AND RecipientEmail IS NOT NULL
        AND RecipientMobile IS NULL)
);

ALTER TABLE dbo.Reminder
ADD BatchId VARCHAR(30) NOT NULL
    CONSTRAINT DF_Reminders_BatchId DEFAULT ('LEGACY');

CREATE TYPE dbo.PaymentReminderJSON AS TABLE
(
    SourceRowId INT NOT NULL PRIMARY KEY,

    -- Loan application details
    [AccountNumber] [nvarchar](100) NOT NULL,
	[LoanId] [nvarchar](100) NOT NULL,
	[ApplicationId] [nvarchar](100) NOT NULL,
    [PaymentAmount] [decimal](18, 2) NOT NULL,
	[LoanDescription] [nvarchar](1000) NULL,
	[OpenDate] [date] NULL,

    -- Contact details
    [MainName] [varchar](500) NULL,
	[CoBorrowerName] [varchar](500) NULL,
	[Email] [nvarchar](640) NULL,
	[Mobile] [nvarchar](30) NULL,

    -- Contact preferences
    [TextOptStatus] [tinyint] NOT NULL,
	[MethodOfContact] [varchar](10) NOT NULL,

    -- Reminder details
    [TemplateId] [int] NOT NULL,
	[DueDate] [date] NOT NULL,
	[ReminderBody] [nvarchar](max) NOT NULL,
	[ContactMethodUsed] [varchar](10) NOT NULL,
	[RecipientEmail] [nvarchar](640) NULL,
	[RecipientMobile] [nvarchar](30) NULL,
);


CREATE OR ALTER PROCEDURE dbo.usp_LoadPaymentReminders
    @RecordsJson NVARCHAR(MAX),
    @BatchId VARCHAR(30)
AS
BEGIN
 SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @Now DATETIME2(7) = SYSUTCDATETIME();

    DECLARE @ApplicationInserted INT = 0;
    DECLARE @ApplicationUpdated INT = 0;
    DECLARE @ContactInserted INT = 0;
    DECLARE @RelationshipInserted INT = 0;
    DECLARE @RelationshipClosed INT = 0;
    DECLARE @ReminderInserted INT = 0;

	DECLARE @Records dbo.PaymentReminderJSON;

	INSERT INTO @Records
	(
		SourceRowId,
		AccountNumber,
		LoanId,
		ApplicationId,
		PaymentAmount,
		LoanDescription,
		OpenDate,
		MainName,
		CoBorrowerName,
		Email,
		Mobile,
		TextOptStatus,
		MethodOfContact,
		TemplateId,
		DueDate,
		ReminderBody,
		ContactMethodUsed,
		RecipientEmail,
		RecipientMobile
	)
	SELECT
		SourceRowId,
		AccountNumber,
		LoanId,
		ApplicationId,
		PaymentAmount,
		LoanDescription,
		OpenDate,
		MainName,
		CoBorrowerName,
		Email,
		Mobile,
		TextOptStatus,
		MethodOfContact,
		TemplateId,
		DueDate,
		ReminderBody,
		ContactMethodUsed,
		RecipientEmail,
		RecipientMobile
	FROM OPENJSON(@RecordsJson)
	WITH
	(
		SourceRowId INT,
		AccountNumber NVARCHAR(100),
		LoanId NVARCHAR(100),
		ApplicationId NVARCHAR(100),
		PaymentAmount DECIMAL(18,2),
		LoanDescription NVARCHAR(1000),
		OpenDate DATE,
		MainName VARCHAR(500),
		CoBorrowerName VARCHAR(500),
		Email NVARCHAR(640),
		Mobile NVARCHAR(30),
		TextOptStatus TINYINT,
		MethodOfContact VARCHAR(10),
		TemplateId INT,
		DueDate DATE,
		ReminderBody NVARCHAR(MAX),
		ContactMethodUsed VARCHAR(10),
		RecipientEmail NVARCHAR(640),
		RecipientMobile NVARCHAR(30)
	);
    BEGIN TRY
        BEGIN TRANSACTION;

        /*========================================================
          STAGE 1: LOAN APPLICATION
          Match on the three-part composite key.
        ========================================================*/

        -- Update existing applications only when details changed.
        UPDATE LA
        SET
            LA.CurrentPaymentAmount = R.PaymentAmount,
            LA.LoanDescription = R.LoanDescription,
            LA.OpenDate = R.OpenDate,
            LA.UpdatedDate = @Now
        FROM dbo.LoanApplication AS LA
        INNER JOIN @Records AS R
            ON LA.AccountNumber = R.AccountNumber
            AND LA.LoanNumber = R.LoanId
            AND LA.ApplicationNumber = R.ApplicationId
        WHERE EXISTS
        (
            SELECT
                LA.CurrentPaymentAmount,
                LA.LoanDescription,
                LA.OpenDate

            EXCEPT

            SELECT
                R.PaymentAmount,
                R.LoanDescription,
                R.OpenDate
        );

        SET @ApplicationUpdated = @@ROWCOUNT;

        -- Insert applications that do not already exist.
        INSERT INTO dbo.LoanApplication
        (
            AccountNumber,
            LoanNumber,
            ApplicationNumber,
            CurrentPaymentAmount,
            LoanDescription,
            OpenDate
        )
        SELECT
            R.AccountNumber,
            R.LoanId,
            R.ApplicationId,
            R.PaymentAmount,
            R.LoanDescription,
            R.OpenDate
        FROM @Records AS R
        WHERE NOT EXISTS
        (
            SELECT 1
            FROM dbo.LoanApplication AS LA
            WHERE LA.AccountNumber = R.AccountNumber
              AND LA.LoanNumber = R.LoanId
              AND LA.ApplicationNumber = R.ApplicationId
        );

        SET @ApplicationInserted = @@ROWCOUNT;

        -- Map source rows to generated LoanApplicationIds.
        CREATE TABLE #ApplicationMap
        (
            SourceRowId INT PRIMARY KEY,
            LoanApplicationId INT NOT NULL
        );

        INSERT INTO #ApplicationMap
        (
            SourceRowId,
            LoanApplicationId
        )
        SELECT
            R.SourceRowId,
            LA.LoanApplicationId
        FROM @Records AS R
        INNER JOIN dbo.LoanApplication AS LA
            ON LA.AccountNumber = R.AccountNumber
            AND LA.LoanNumber = R.LoanId
            AND LA.ApplicationNumber = R.ApplicationId;


        /*========================================================
          STAGE 2: CONTACT
          Match all four fields, including NULL values.
        ========================================================*/

        -- First identify distinct contact combinations in the input.
        CREATE TABLE #ContactSource
        (
            ContactSourceId INT IDENTITY(1,1) PRIMARY KEY,
            MainName VARCHAR(500) NULL,
            CoBorrowerName VARCHAR(500) NULL,
            Email NVARCHAR(640) NULL,
            Mobile NVARCHAR(30) NULL
        );

        INSERT INTO #ContactSource
        (
            MainName,
            CoBorrowerName,
            Email,
            Mobile
        )
        SELECT DISTINCT
            MainName,
            CoBorrowerName,
            Email,
            Mobile
        FROM @Records;

        -- Insert contacts that do not already exist.
        INSERT INTO dbo.Contact
        (
            MainName,
            CoBorrowerName,
            Email,
            Mobile
        )
        SELECT
            CS.MainName,
            CS.CoBorrowerName,
            CS.Email,
            CS.Mobile
        FROM #ContactSource AS CS
        WHERE NOT EXISTS
        (
            SELECT 1
            FROM dbo.Contact AS C
            WHERE
                (C.MainName = CS.MainName
                    OR (C.MainName IS NULL AND CS.MainName IS NULL))
            AND (C.CoBorrowerName = CS.CoBorrowerName
                    OR (C.CoBorrowerName IS NULL
                        AND CS.CoBorrowerName IS NULL))
            AND (C.Email = CS.Email
                    OR (C.Email IS NULL AND CS.Email IS NULL))
            AND (C.Mobile = CS.Mobile
                    OR (C.Mobile IS NULL AND CS.Mobile IS NULL))
        );

        SET @ContactInserted = @@ROWCOUNT;

        -- Map each distinct input contact to its ContactId.
        CREATE TABLE #ContactMap
        (
            ContactSourceId INT PRIMARY KEY,
            ContactId INT NOT NULL
        );

        INSERT INTO #ContactMap
        (
            ContactSourceId,
            ContactId
        )
        SELECT
            CS.ContactSourceId,
            C.ContactId
        FROM #ContactSource AS CS
        CROSS APPLY
        (
            SELECT TOP (1)
                C.ContactId
            FROM dbo.Contact AS C
            WHERE
                (C.MainName = CS.MainName
                    OR (C.MainName IS NULL AND CS.MainName IS NULL))
            AND (C.CoBorrowerName = CS.CoBorrowerName
                    OR (C.CoBorrowerName IS NULL
                        AND CS.CoBorrowerName IS NULL))
            AND (C.Email = CS.Email
                    OR (C.Email IS NULL AND CS.Email IS NULL))
            AND (C.Mobile = CS.Mobile
                    OR (C.Mobile IS NULL AND CS.Mobile IS NULL))
            ORDER BY C.ContactId
        ) AS C;


        /*========================================================
          STAGE 3: APPLICATION CONTACT
          Maintain the historical relationship and preferences.
        ========================================================*/

        -- Combine the application and contact identity mappings.
        CREATE TABLE #Prepared
        (
            SourceRowId INT PRIMARY KEY,
            LoanApplicationId INT NOT NULL,
            ContactId INT NOT NULL,
            TextingOptStatus TINYINT NOT NULL,
            PreferredMethodOfContact VARCHAR(10) NOT NULL,
            CurrentPaymentAmount DECIMAL(18,2) NOT NULL,
            TemplateId INT NOT NULL,
            DueDate DATE NOT NULL,
            ReminderBody NVARCHAR(MAX) NOT NULL,
            ContactMethodUsed VARCHAR(10) NOT NULL,
            RecipientEmail NVARCHAR(640) NULL,
            RecipientMobile NVARCHAR(30) NULL
        );

        INSERT INTO #Prepared
        (
            SourceRowId,
            LoanApplicationId,
            ContactId,
            TextingOptStatus,
            PreferredMethodOfContact,
            CurrentPaymentAmount,
            TemplateId,
            DueDate,
            ReminderBody,
            ContactMethodUsed,
            RecipientEmail,
            RecipientMobile
        )
        SELECT
            R.SourceRowId,
            AM.LoanApplicationId,
            CM.ContactId,
            R.TextOptStatus,
            R.MethodOfContact,
            R.PaymentAmount,
            R.TemplateId,
            R.DueDate,
            R.ReminderBody,
            R.ContactMethodUsed,
            R.RecipientEmail,
            R.RecipientMobile
        FROM @Records AS R
        INNER JOIN #ApplicationMap AS AM
            ON AM.SourceRowId = R.SourceRowId
        INNER JOIN #ContactSource AS CS
            ON (CS.MainName = R.MainName
                OR (CS.MainName IS NULL AND R.MainName IS NULL))
            AND (CS.CoBorrowerName = R.CoBorrowerName
                OR (CS.CoBorrowerName IS NULL
                    AND R.CoBorrowerName IS NULL))
            AND (CS.Email = R.Email
                OR (CS.Email IS NULL AND R.Email IS NULL))
            AND (CS.Mobile = R.Mobile
                OR (CS.Mobile IS NULL AND R.Mobile IS NULL))
        INNER JOIN #ContactMap AS CM
            ON CM.ContactSourceId = CS.ContactSourceId;

        -- Close the active relationship when the contact or
        -- either tracked preference has changed.
        UPDATE AC
        SET AC.EffectiveTo = @Now
        FROM dbo.ApplicationContact AS AC
        INNER JOIN #Prepared AS P
            ON P.LoanApplicationId = AC.LoanApplicationId
        WHERE AC.EffectiveTo IS NULL
          AND
          (
              AC.ContactId <> P.ContactId
              OR AC.TextingOptStatus <> P.TextingOptStatus
              OR AC.PreferredMethodOfContact
                    <> P.PreferredMethodOfContact
          );

        SET @RelationshipClosed = @@ROWCOUNT;

        -- Insert a new active relationship only when none exists.
        INSERT INTO dbo.ApplicationContact
        (
            LoanApplicationId,
            ContactId,
            TextingOptStatus,
            PreferredMethodOfContact,
            EffectiveFrom,
            EffectiveTo
        )
        SELECT
            P.LoanApplicationId,
            P.ContactId,
            P.TextingOptStatus,
            P.PreferredMethodOfContact,
            @Now,
            NULL
        FROM #Prepared AS P
        WHERE NOT EXISTS
        (
            SELECT 1
            FROM dbo.ApplicationContact AS AC
            WHERE AC.LoanApplicationId = P.LoanApplicationId
              AND AC.EffectiveTo IS NULL
        );

        SET @RelationshipInserted = @@ROWCOUNT;

        -- Resolve the active ApplicationContactId for every source row.
        CREATE TABLE #RelationshipMap
        (
            SourceRowId INT PRIMARY KEY,
            ApplicationContactId INT NOT NULL
        );

        INSERT INTO #RelationshipMap
        (
            SourceRowId,
            ApplicationContactId
        )
        SELECT
            P.SourceRowId,
            AC.ApplicationContactId
        FROM #Prepared AS P
        CROSS APPLY
        (
            SELECT TOP (1)
                AC.ApplicationContactId
            FROM dbo.ApplicationContact AS AC
            WHERE AC.LoanApplicationId = P.LoanApplicationId
              AND AC.ContactId = P.ContactId
              AND AC.TextingOptStatus = P.TextingOptStatus
              AND AC.PreferredMethodOfContact =
                    P.PreferredMethodOfContact
              AND AC.EffectiveTo IS NULL
            ORDER BY AC.ApplicationContactId DESC
        ) AS AC;


        /*========================================================
          STAGE 4: REMINDER
          Insert a new historical snapshot for every input row.
        ========================================================*/

        INSERT INTO dbo.Reminder
		(
			ApplicationContactId,
			PaymentAmount,
			TemplateId,
			DueDate,
			RecipientEmail,
			RecipientMobile,
			Body,
			ContactMethodUsed,
			BatchId
		)
		SELECT
			RM.ApplicationContactId,
			P.CurrentPaymentAmount,
			P.TemplateId,
			P.DueDate,
			P.RecipientEmail,
			P.RecipientMobile,
			P.ReminderBody,
			P.ContactMethodUsed,
			@BatchId
		FROM #Prepared AS P
		INNER JOIN #RelationshipMap AS RM
			ON RM.SourceRowId = P.SourceRowId;

		SET @ReminderInserted = @@ROWCOUNT;

        COMMIT TRANSACTION;

        -- Return loading statistics to Python.
        SELECT
            (SELECT COUNT(*) FROM @Records) AS InputRecordCount,
            @ApplicationInserted AS ApplicationsInserted,
            @ApplicationUpdated AS ApplicationsUpdated,
            @ContactInserted AS ContactsInserted,
            @RelationshipClosed AS RelationshipsClosed,
            @RelationshipInserted AS RelationshipsInserted,
            @ReminderInserted AS RemindersInserted;

    END TRY
    BEGIN CATCH

        IF @@TRANCOUNT > 0
            ROLLBACK TRANSACTION;

        THROW;

    END CATCH;
END;
