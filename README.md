# rnm
![Untitled Diagram](https://github.com/user-attachments/assets/0e68bff8-c41a-4171-b350-678e3bb0b52d)

1. Setup K3S cluster on dedicated VM
    curl -sfL https://get.k3s.io | INSTALL_K3S_EXEC="--disable=traefik" sh -
    sudo cat /etc/rancher/k3s/config.yaml > .kube/config
    Also save this config in your home directory
    Disable firewall if needed or add necessary ports to allow connections
    Get IP address of this VM, you will need it later
2. Setup postgresql server
    Create database rickandmorty
3. Setup Helm on your VM
    curl -fsSL -o get_helm.sh https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3
    chmod 700 get_helm.sh
    ./get_helm.sh
4. Setup Nginx Ingress Controller on your Cluster
    helm upgrade --install ingress-nginx ingress-nginx \
    --repo https://kubernetes.github.io/ingress-nginx \
    --namespace ingress-nginx --create-namespace
5. Update hosts file
    App uses "rnm.local" URL so point it to the dedicated VM IP address 
6. Setup Github Self-Hosted Agent in network 
    Update Deployment pipeline to use this agent
    Agent must contain HELM and Kubectl with .kube/config pointing to the cluster
7. Create Secrets in GithubRepo
    DATABASE_CONNECTION_STRING - to setup database connection secret in k8s
    DOCKER_USERNAME and DOCKER_PASSWORD - to update dockerhub in CI
8. Run Deployment Pipeline
9. After Deployment test http://rnm.local http://rnm.local/characters http://rnm.local/healthcheck
