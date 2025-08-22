## ⚙️ API Local Settings Setup

This project’s APIs use `local.settings.json` for environment variables when running the Azure Functions backend locally.  

### Local Development
1. Create a new file named `local.settings.json` inside the path:  

`aitut-backend/src/aitut_api/`

2. Copy and paste the following template into it:

```jsonc
{
  "IsEncrypted": false,
  "Values": {
    // Required by Azure Functions to know the language runtime
    "FUNCTIONS_WORKER_RUNTIME": "python",

    // Marks the current environment (can be "development" or "production")
    "ENV": "development",

    // Storage account connection string
    // For local dev, "UseDevelopmentStorage=true" uses the Azurite emulator
    "AzureWebJobsStorage": "UseDevelopmentStorage=true",

    // MongoDB connection string
    "MONGODB_URI": "<your-mongodb-uri>",

    // Database and collection names for each API
    "USER_DB_NAME": "userdb",
    "USER_COLLECTION_NAME": "users",
    "PROGRESS_COLLECTION_NAME": "progress",
    "INTERACTION_COLLECTION_NAME": "interactions",
    "GROUP_COLLECTION_NAME": "groups",
    "GMEMBERS_COLLECTION_NAME": "groupmembers",

    "COURSE_DB_NAME": "coursedb",
    "COURSE_COLLECTION_NAME": "courses",
    "MODULE_COLLECTION_NAME": "modules",
    "CHAPTER_COLLECTION_NAME": "chapters",
    "MATERIAL_COLLECTION_NAME": "materials"
  }
}
```
3. Replace placeholder values (e.g., <your-mongodb-uri>) with your actual configuration.

4. Do not commit this file — it’s already in .gitignore.

5. Remove comments, JSON file doesn't support comments.

### Deployment on Azure

1. `local.settings.json` is not used in Azure.

2. Set/add the same keys in your Azure Function App → Settings → Environment Variables.

3. Ensure all keys from the template above are configured there so APIs run properly in production.

## 🚀 Deployment Config Setup
When deploying APIs to Azure, a separate `config.json` is required. This file contains the resource and subscription details needed for deployment.

### Deployment Setup

1. Inside the path:

`aitut-backend/scripts/deployment/`

create a new file named `config.json`.

2. Copy and paste the following template into it:

```jsonc
{
  "functionAppName": "<your-function-app-name>",
  "resourceGroupName": "<your-resource-group>",
  "subscriptionId": "<your-azure-subscription-id>",
  "location": "<deployment-location>",
  "runtime": "<runtime-version>", 
  "operatingSystem": "Linux",
  "planName": "WestUS3LinuxDynamicPlan",
  "planSku": "Y1"
}
```

3. Replace placeholders with actual Azure setup values.

4. Do not commit this file — it’s already in .gitignore

5. This file is only needed locally for deployment scripts.