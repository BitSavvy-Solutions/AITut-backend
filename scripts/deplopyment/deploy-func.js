const { spawn, exec } = require('child_process');
const path = require('path');
const fs = require('fs');

// Configuration
const config = {
    functionAppName: 'aitutfunc', // Updated function app name
    resourceGroupName: 'AITut', // Updated resource group
    subscriptionId: '605abca9-3199-416f-961b-ef7e718510c6',
    location: 'westus3' // Updated location format
};

// Execute command with live logging
function executeCommand(command, args) {
    return new Promise((resolve, reject) => {
        const process = spawn(command, args, { shell: true });

        process.stdout.on('data', (data) => {
            console.log(data.toString());
        });

        process.stderr.on('data', (data) => {
            console.error(data.toString());
        });

        process.on('close', (code) => {
            if (code === 0) {
                resolve();
            } else {
                reject(`Command failed with code ${code}`);
            }
        });
    });
}

// Check Azure CLI installation
async function checkAzureCLI() {
    console.log('Checking Azure CLI installation...');
    try {
        await executeCommand('az', ['--version']);
        console.log('Azure CLI is installed.');
        return true;
    } catch (error) {
        throw new Error('Azure CLI is not installed. Please install it first.');
    }
}

// Deploy Function
async function deployFunction() {
    try {
        console.log('\n=== Starting Azure Function Deployment to NEW App ===\n');
        
        // Check prerequisites
        await checkAzureCLI();

        // Set subscription
        console.log('\nSetting Azure subscription...');
        await executeCommand('az', ['account', 'set', '--subscription', config.subscriptionId]);
        
        // Show current subscription
        console.log('\nVerifying subscription context...');
        await executeCommand('az', ['account', 'show']);

        // Check if Function App exists - create if it doesn't
        console.log('\nVerifying/Creating Function App...');
        try {
            await executeCommand('az', ['functionapp', 'show', 
                '--name', config.functionAppName,
                '--resource-group', config.resourceGroupName
            ]);
            console.log('Function App already exists, proceeding with deployment...');
        } catch (error) {
            console.log('Function App does not exist, creating it...');
            
            // Create storage account if needed
            const storageName = config.functionAppName.replace(/-/g, '') + 'storage';
            await executeCommand('az', [
                'storage', 'account', 'create',
                '--name', storageName,
                '--resource-group', config.resourceGroupName,
                '--location', config.location,
                '--sku', 'Standard_LRS'
            ]);
            
            // Create function app with Linux and consumption plan
            await executeCommand('az', [
                'functionapp', 'create',
                '--name', config.functionAppName,
                '--resource-group', config.resourceGroupName,
                '--storage-account', storageName,
                '--consumption-plan-location', config.location,
                '--runtime', 'node',
                '--runtime-version', '18',
                '--functions-version', '4',
                '--os-type', 'Linux', // Explicitly specify Linux
                '--plan', 'WestUS3LinuxDynamicPlan' // Specify the plan name
            ]);
            
            // Wait for Function App to be ready
            console.log('Waiting for Function App to be fully provisioned...');
            await new Promise(resolve => setTimeout(resolve, 30000));
        }

        // Deploy using Azure Functions Core Tools
        console.log('\nDeploying Function App...');
        await executeCommand('func', ['azure', 'functionapp', 'publish', config.functionAppName, '--verbose']);

        console.log('\n=== Deployment completed successfully! ===\n');
        console.log(`Function URL: https://${config.functionAppName}.azurewebsites.net`);
    } catch (error) {
        console.error('\nDeployment failed:', error);
        process.exit(1);
    }
}

// Execute deployment
deployFunction();
